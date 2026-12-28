"""Background side of the web app: one watcher per printer, the video index, printer tests."""
import json
import logging
import os
import re
import ssl
import subprocess
import threading
from datetime import datetime
from types import SimpleNamespace

import paho.mqtt.client as mqtt

import main as cli
import mqtt_watch
import notifier
import processing
import store
from ftp_client import FTP_ERRORS, PrinterFTP
from tunnel_client import EXTERNAL, INTERNAL, TUNNEL_ERRORS, PrinterTunnel

log = logging.getLogger("timelapse.service")

VIDEO_EXTENSIONS = (".mp4", ".avi")


def notify(kind, printer=None, video_path=None, want_result=False, **data):
    """Record an in-app notification and send it to the user's channels.

    Channel delivery runs in the background unless want_result is set, in which
    case it runs now and returns a notifier.DispatchResult (used to decide
    whether the local video can be removed after it was sent out).
    """
    store.add_notification(kind, printer, **data)
    event_type = notifier.event_for(kind, data)
    return notifier.dispatch(event_type, kind=kind, printer=printer, data=data,
                             video_path=video_path, sync=want_result)


# --- activity log ------------------------------------------------------------

class ActivityHandler(logging.Handler):
    """Copies the watcher's log lines into the activity table shown in the UI."""

    def emit(self, record):
        try:
            message = record.getMessage()
            m = re.match(r"\[(.+?)\] (.*)", message, re.S)
            printer, text = (m[1], m[2]) if m else (None, message)
            store.add_activity(record.levelname.lower(), printer, text)
        except Exception:
            self.handleError(record)


def capture_activity():
    handler = ActivityHandler(level=logging.INFO)
    for name in ("timelapse", "mqtt_watch", "processing"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.addHandler(handler)


# --- settings as the watcher's options --------------------------------------

def current_args():
    """The saved settings in the shape of main.py's command-line flags."""
    s = store.get_settings()
    return SimpleNamespace(
        all=False,
        save_all_events=s["save_all_events"],
        do_not_delete=not s["delete_from_printer"],
        no_make_streamable=not s["convert"],
        no_gpu=not s["use_gpu"],
        upscale=s["upscale"],
        speed=float(s["speed"]),
        keep_after_upload=s["keep_after_upload"],
    )


# --- video index -------------------------------------------------------------

SAVED_NAME = re.compile(
    r"^(?P<name>.+)_(?P<d>\d{2})-(?P<m>\d{2})-(?P<y>\d{2})_(?P<result>completed|failed|cancelled)(?:_\d+)?$")
PRINTER_NAME = re.compile(r"^video_(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})")


def _describe(stem, mtime):
    """Print name, result and time of a video, worked out from its file name."""
    modified = datetime.fromtimestamp(mtime)
    m = SAVED_NAME.match(stem)
    if m:
        try:
            day = modified.replace(year=2000 + int(m["y"]), month=int(m["m"]), day=int(m["d"]))
        except ValueError:
            day = modified
        return m["name"], m["result"], day.isoformat(timespec="seconds")
    m = PRINTER_NAME.match(stem)
    if m:
        y, mo, d, h, mi, s = m.groups()
        return stem, "imported", f"{y}-{mo}-{d}T{h}:{mi}:{s}"
    return stem, "imported", modified.isoformat(timespec="seconds")


def index_file(path, printer, print_name=None, result=None, finished_at=None):
    """Add (or refresh) one video file in the library."""
    rel = os.path.relpath(path, store.VIDEOS_DIR).replace("\\", "/")
    if print_name is None:
        stem = os.path.splitext(os.path.basename(path))[0]
        print_name, result, finished_at = _describe(stem, os.path.getmtime(path))
    duration = processing.get_duration(path) if processing.ffmpeg_available() else None
    store.upsert_video(rel, printer, print_name, result, finished_at, os.path.getsize(path), duration)


def remove_leftovers():
    """Delete half-written files of a download or conversion that a restart interrupted.

    Only safe at startup, before any watcher or import runs.
    """
    for root, _, files in os.walk(store.VIDEOS_DIR):
        for name in files:
            if name.endswith((".part", ".converting.mp4")):
                try:
                    os.remove(os.path.join(root, name))
                    log.info("removed unfinished file %s", name)
                except OSError as e:
                    log.warning("could not remove unfinished file %s: %s", name, e)


def sync_library():
    """Make the library match the videos folder: index new files, forget deleted ones."""
    known = store.video_paths()
    folders = {cli.printer_folder(p["name"]): p["name"] for p in store.list_printers()}
    seen = set()
    for root, _, files in os.walk(store.VIDEOS_DIR):
        for name in files:
            if not name.lower().endswith(VIDEO_EXTENSIONS) or name.endswith(".converting.mp4"):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, store.VIDEOS_DIR).replace("\\", "/")
            seen.add(rel)
            if rel not in known:
                folder = rel.split("/")[0] if "/" in rel else ""
                try:
                    index_file(full, folders.get(folder, folder or "unknown"))
                except OSError as e:
                    log.warning("could not index %s: %s", rel, e)
    for rel, video_id in known.items():
        if rel not in seen:
            store.delete_video(video_id)


def video_file(video):
    """Absolute path of a library video, or None when it is outside the videos folder or gone."""
    base = os.path.realpath(store.VIDEOS_DIR)
    full = os.path.realpath(os.path.join(base, video["path"]))
    if not full.startswith(base + os.sep) or not os.path.isfile(full):
        return None
    return full


def thumbnail(video):
    """Path of a JPEG made from the last second of the video (created on first use)."""
    thumb = os.path.join(store.THUMBS_DIR, f"{video['id']}.jpg")
    if os.path.exists(thumb):
        return thumb
    source = video_file(video)
    if not source or not processing.ffmpeg_available():
        return None
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-1", "-i", source,
         "-vf", "scale=480:-2", "-update", "1", "-q:v", "5", thumb],
        capture_output=True)
    return thumb if result.returncode == 0 and os.path.exists(thumb) else None


def remove_video(video):
    source = video_file(video)
    if source:
        os.remove(source)
    thumb = os.path.join(store.THUMBS_DIR, f"{video['id']}.jpg")
    if os.path.exists(thumb):
        os.remove(thumb)
    store.delete_video(video["id"])


# --- watchers ----------------------------------------------------------------

class ManagedWorker(cli.PrinterWorker):
    """The command-line watcher, reading its options from the saved settings."""

    def __init__(self, row):
        self.ftp_ok = None
        self.videos_on_printer = None
        self.videos_internal = None   # None = this printer has no file channel
        printer = {k: row[k] for k in ("name", "ip", "access_code", "serial")}
        out_dir = os.path.join(store.VIDEOS_DIR, cli.printer_folder(row["name"]))
        os.makedirs(out_dir, exist_ok=True)
        super().__init__(printer, out_dir, None, None)

    # Settings can change while the worker runs, so they are read on every use.
    # The web app sends videos to the channels itself (see video_saved) and
    # decides retention there, so the shared processing step neither uploads nor
    # deletes: config is empty and keep_after_upload is forced on.
    def _managed_args(self):
        args = current_args()
        args.keep_after_upload = True
        return args

    args = property(lambda self: self._managed_args(), lambda self, value: None)
    config = property(lambda self: {}, lambda self, value: None)

    def printer_names(self):
        """File name -> (print name, finish time) for the videos on the printer.

        Comes from the file channel, so it is empty for printers without one.
        """
        if not self.tunnel_ok:
            return {}
        names = {}
        with self.tunnel() as tunnel:
            for storage in (EXTERNAL, INTERNAL):
                for f in tunnel.list_files("timelapse", storage):
                    stem = os.path.splitext(f["name"])[0]
                    title = mqtt_watch.clean_print_name(f.get("model_name")) if f.get("model_name") else stem
                    when = (datetime.fromtimestamp(f["time"]).isoformat(timespec="seconds")
                            if f.get("time") else None)
                    names[stem] = (title, when)
        return names

    def name_imported_videos(self):
        """Replace the file-name titles of imported videos with their real print names."""
        try:
            for stem, (title, when) in self.printer_names().items():
                if title != stem and when:
                    store.name_imported_video(self.label, stem, title, when)
        except TUNNEL_ERRORS as e:
            log.warning("[%s] could not read the print names from the printer: %s", self.label, e)

    def import_storage(self, storage, args, on_saved):
        """Copy the videos of one storage into the library over the file channel.

        Returns False on a problem.
        """
        videos = self.list_channel(storage)
        if not videos:
            return videos is not None
        downloaded, ok = [], True
        try:
            with self.tunnel() as tunnel:
                for video in reversed(videos):  # newest first
                    dest = os.path.join(self.out_dir, video.name)
                    converted = os.path.splitext(dest)[0] + "_streamable.mp4"
                    if video.size == 0 or os.path.exists(converted) or (
                            os.path.exists(dest) and os.path.getsize(dest) == video.size):
                        continue  # empty on the printer, or already here
                    tunnel.download(video.path, dest, video.size)
                    log.info("[%s] downloaded %s from the %s storage", self.label, video.name, storage)
                    downloaded.append(dest)
        except TUNNEL_ERRORS as e:
            log.error("[%s] import from the %s storage stopped: %s", self.label, storage, e)
            ok = False
        for path in downloaded:
            converted = os.path.splitext(path)[0] + "_streamable.mp4"
            saved = processing.process_video(path, converted, args, {}, None)
            if saved:
                on_saved(saved)
        return ok

    def take_snapshot(self):
        before = self.ftp_ok
        self.ftp_ok = super().take_snapshot()
        self.videos_internal = len(self.snapshot_internal) if self.tunnel_ok else None
        self.name_imported_videos()
        if self.ftp_ok:
            self.videos_on_printer = len(self.snapshot)
            if before is False:
                notify("file_access_restored", self.label)
        elif before is not False:
            notify("file_access_backup" if self.using_backup else "file_access_failed", self.label)
        if self.using_backup:
            self.videos_on_printer = len(self.snapshot)
        return self.ftp_ok

    def handle_print_end(self, event):
        self._fetched = False
        super().handle_print_end(event)
        if self._fetched:
            return
        if event.kind != mqtt_watch.COMPLETED and not self.args.save_all_events:
            # Not saved because of the options; still worth telling the user.
            notify("print_ended", self.label, name=event.print_name, result=event.kind)
        else:
            notify("video_missing", self.label, name=event.print_name, result=event.kind)

    def video_saved(self, event, path):
        self._fetched = True
        if not path:
            notify("video_saved", self.label, name=event.print_name, result=event.kind)
            return
        # Send the saved video to the channels, then decide whether to keep the
        # local copy (the "keep after upload" option).
        keep = store.get_settings()["keep_after_upload"]
        result = notify("video_saved", self.label, video_path=path, want_result=True,
                        name=event.print_name, result=event.kind)
        if not keep and result and result.video_delivered_all:
            os.remove(path)
            log.info("[%s] sent the video to every channel and removed the local copy: %s",
                     self.label, os.path.basename(path))
            return
        index_file(path, self.label, event.print_name, event.kind, store.now_iso())


class Manager:
    """Starts and stops one MQTT client + worker per printer."""

    def __init__(self):
        self.units = {}       # printer id -> SimpleNamespace(worker, client, tracker, connected)
        self.importing = set()

    def start_all(self):
        for row in store.list_printers():
            self.start_printer(row)

    def start_printer(self, row):
        worker = ManagedWorker(row)
        unit = SimpleNamespace(worker=worker, tracker=mqtt_watch.PrintTracker(), connected=False,
                               was_connected=False, client=None)

        def on_connection_change(connected):
            # The printer came back (for example after a restart): if its file
            # service was failing, check it again.
            if connected and unit.was_connected and worker.ftp_ok is False:
                worker.events.put(mqtt_watch.PrintEvent(mqtt_watch.STARTED, ""))
            unit.connected = connected
            unit.was_connected = unit.was_connected or connected

        unit.client = mqtt_watch.start_mqtt(worker.printer, worker.events.put,
                                            on_connection_change, unit.tracker)
        worker.start()
        self.units[row["id"]] = unit

    def stop_printer(self, printer_id):
        unit = self.units.pop(printer_id, None)
        if unit:
            unit.client.disconnect()
            unit.client.loop_stop()
            unit.worker.events.put(None)

    def restart_printer(self, row):
        self.stop_printer(row["id"])
        self.start_printer(row)

    def status(self, row):
        unit = self.units.get(row["id"])
        if not unit:
            return {"mqtt_connected": False}
        tracker, live = unit.tracker, unit.connected
        # Serial and model are found over MQTT; remember them.
        for key, detected in (("serial", unit.worker.printer.get("serial")), ("model", tracker.info.get("model"))):
            if detected and not row[key]:
                store.update_printer(row["id"], **{key: detected})
                row[key] = detected
        return {
            "mqtt_connected": live,
            "state": tracker.state if live else None,
            "print_name": mqtt_watch.clean_print_name(tracker.job_name) if live and tracker.job_name else None,
            "percent": tracker.info.get("percent") if live else None,
            "remaining_minutes": tracker.info.get("remaining_minutes") if live else None,
            "timelapse": tracker.info.get("timelapse") if live else None,
            "ftp_ok": unit.worker.ftp_ok,
            "videos_on_printer": unit.worker.videos_on_printer,
            "videos_internal": unit.worker.videos_internal,
            "file_backup": unit.worker.ftp_ok is False and unit.worker.using_backup,
            "importing": row["id"] in self.importing,
        }

    def note_probe(self, row, probe):
        """Show the result of a manual test on the printer's card, without connecting again."""
        unit = self.units.get(row["id"])
        if unit:
            if probe["ftp"] and unit.worker.ftp_ok is False:
                notify("file_access_restored", row["name"])
                unit.worker.using_backup = False
            unit.worker.ftp_ok = probe["ftp"]
            if probe["ftp"]:
                unit.worker.videos_on_printer = probe["videos"]
            if probe["videos_internal"] is not None:
                unit.worker.videos_internal = probe["videos_internal"]

    def import_all(self, row):
        """Copy every finished video that is on the printer into the library (like --all)."""
        unit = self.units.get(row["id"])
        if not unit or row["id"] in self.importing:
            return False
        self.importing.add(row["id"])
        name = row["name"]

        def job():
            try:
                log.info("[%s] importing the videos that are on the printer", name)
                args = current_args()
                args.all = True
                saved = []

                def on_saved(path):
                    index_file(path, name)
                    saved.append(path)

                # Old videos are not sent to Telegram: an import would flood the channel.
                ok = cli.download_existing(unit.worker.printer, unit.worker.out_dir, args, {},
                                           only_latest=False, on_saved=on_saved)
                if not ok and unit.worker.tunnel_ok:
                    log.info("[%s] FTP failed; importing the USB videos over the backup file channel", name)
                    ok = unit.worker.import_storage(EXTERNAL, args, on_saved)
                ok = unit.worker.import_storage(INTERNAL, args, on_saved) and ok
                if ok:
                    log.info("[%s] import finished: %d new videos", name, len(saved))
                else:
                    log.error("[%s] import stopped early after %d new videos", name, len(saved))
                notify("import_finished" if ok else "import_failed", name, count=len(saved))
                unit.worker.take_snapshot()
            except Exception:
                log.exception("[%s] import failed", name)
                notify("import_failed", name, count=0)
            finally:
                self.importing.discard(row["id"])

        threading.Thread(target=job, daemon=True, name=f"import-{name}").start()
        return True


# --- testing a printer -------------------------------------------------------

def probe_printer(ip, access_code, timeout=8):
    """Try both connections to a printer and report what was found. Changes nothing."""
    found = {"mqtt": False, "ftp": False, "serial": None, "model": None, "state": None,
             "timelapse": None, "videos": None, "videos_internal": None,
             "mqtt_error": None, "ftp_error": None}
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    done = threading.Event()

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            found["mqtt_error"] = f"The printer refused the access code ({reason_code})"
            done.set()
            return
        found["mqtt"] = True
        client.subscribe("device/+/report")

    def on_message(client, userdata, message):
        try:
            if not found["serial"]:
                found["serial"] = message.topic.split("/")[1]
                topic = f"device/{found['serial']}/request"
                client.publish(topic, json.dumps({"info": {"sequence_id": "0", "command": "get_version"}}))
                client.publish(topic, json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))
            data = json.loads(message.payload)
            for module in (data.get("info") or {}).get("module") or []:
                if module.get("name") == "ota" and module.get("product_name"):
                    found["model"] = module["product_name"]
            report = data.get("print") or {}
            if "gcode_state" in report:
                found["state"] = report["gcode_state"]
                ipcam = report.get("ipcam") or {}
                if "timelapse" in ipcam:
                    found["timelapse"] = ipcam["timelapse"] == "enable"
            if found["model"] and found["state"]:
                done.set()
        except Exception:
            pass  # a message we cannot read is not a failed test

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set("bblp", access_code)
    client.tls_set_context(context)
    client.on_connect, client.on_message = on_connect, on_message
    client.connect_timeout = 5
    try:
        client.connect(ip, 8883, keepalive=30)
        client.loop_start()
        done.wait(timeout)
        client.disconnect()
        client.loop_stop()
        if not found["mqtt"] and not found["mqtt_error"]:
            found["mqtt_error"] = "The printer did not answer"
    except (OSError, ValueError) as e:
        found["mqtt_error"] = f"Cannot reach the printer at {ip}: {e}"

    try:
        with PrinterFTP(ip, access_code, timeout=10) as ftp:
            found["videos"] = len(ftp.list_videos())
            found["ftp"] = True
    except FTP_ERRORS as e:
        found["ftp_error"] = str(e)

    if found["mqtt"]:
        # Newer printers also keep videos on internal storage, which FTP does not show.
        # Stays None on printers without the file channel (port 6000).
        try:
            with PrinterTunnel(ip, access_code, timeout=5) as tunnel:
                found["videos_internal"] = len(tunnel.list_files("timelapse", INTERNAL))
        except TUNNEL_ERRORS:
            pass
    return found
