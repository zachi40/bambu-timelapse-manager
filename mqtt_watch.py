"""Follow a Bambu Lab printer over its local MQTT broker and report print start/end."""
import json
import logging
import os
import re
import ssl
import uuid
from dataclasses import dataclass

import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)

ACTIVE_STATES = {"PREPARE", "SLICING", "RUNNING", "PAUSE"}
END_STATES = {"FINISH", "FAILED"}
# print_error value the printer reports when the user cancels a print (0300-400C).
CANCELLED_PRINT_ERROR = 0x0300400C

STARTED = "started"
COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"


@dataclass(frozen=True)
class PrintEvent:
    kind: str        # started | completed | failed | cancelled
    print_name: str  # cleaned, safe to use in a file name


def clean_print_name(raw):
    """Turn the printer's job name into something safe for a file name."""
    name = os.path.basename((raw or "").replace("\\", "/"))
    for suffix in (".gcode.3mf", ".3mf", ".gcode"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
            break
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = re.sub(r"\s+", "_", name).strip("._")
    return name or "print"


class PrintTracker:
    """Turns the stream of MQTT status reports into start/end events.

    P1/A1 printers only send the fields that changed, so the last known
    values are kept between messages. An end event is produced only when the
    printer was seen printing first: a printer that is already in FINISH when
    we connect does not trigger anything.
    """

    def __init__(self):
        self.state = None
        self.job_name = None
        self.print_error = 0
        # Extra live values for display: percent, remaining_minutes, timelapse (bool).
        self.info = {}

    def feed(self, payload):
        if not isinstance(payload, dict):
            return None
        info = payload.get("info")
        if isinstance(info, dict):  # answer to get_version
            for module in info.get("module") or []:
                if isinstance(module, dict) and module.get("name") == "ota" and module.get("product_name"):
                    self.info["model"] = module["product_name"]
        report = payload.get("print")
        if not isinstance(report, dict):
            return None
        if "mc_percent" in report:
            self.info["percent"] = report["mc_percent"]
        if "mc_remaining_time" in report:
            self.info["remaining_minutes"] = report["mc_remaining_time"]
        ipcam = report.get("ipcam")
        if isinstance(ipcam, dict) and "timelapse" in ipcam:
            self.info["timelapse"] = ipcam["timelapse"] == "enable"
        name = report.get("subtask_name") or report.get("gcode_file")
        if name:
            self.job_name = name
        if "print_error" in report:
            self.print_error = report["print_error"]

        new_state = report.get("gcode_state")
        if not new_state or new_state == self.state:
            return None
        old_state, self.state = self.state, new_state

        print_name = clean_print_name(self.job_name)
        if new_state in ACTIVE_STATES and old_state not in ACTIVE_STATES:
            return PrintEvent(STARTED, print_name)
        if new_state in END_STATES and old_state in ACTIVE_STATES:
            if new_state == "FINISH":
                return PrintEvent(COMPLETED, print_name)
            if self.print_error == CANCELLED_PRINT_ERROR:
                return PrintEvent(CANCELLED, print_name)
            return PrintEvent(FAILED, print_name)
        return None


def start_mqtt(printer, on_event, on_connection_change=lambda connected: None, tracker=None):
    """Connect to the printer's MQTT broker in a background thread.

    on_event(PrintEvent) is called from the MQTT thread, so it must return
    quickly. The client reconnects by itself when the connection drops.
    Pass your own PrintTracker to read the printer's live state from it.
    """
    label = printer["name"]
    # Without a serial in the config, subscribe with a wildcard and learn the
    # serial from the topic of the first message (device/<serial>/report).
    serial = printer.get("serial")
    tracker = tracker or PrintTracker()

    def request_full_status():
        topic = f"device/{serial}/request"
        # P1/A1 printers otherwise only send the fields that changed.
        client.publish(topic, json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))
        # The answer carries the model name (tracker.info["model"]).
        client.publish(topic, json.dumps({"info": {"sequence_id": "0", "command": "get_version"}}))

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"timelapse-downloader-{uuid.uuid4().hex[:8]}",
    )
    client.username_pw_set("bblp", printer["access_code"])
    # The printer uses a self-signed certificate, so it cannot be verified.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    client.tls_set_context(context)
    client.reconnect_delay_set(min_delay=1, max_delay=60)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("[%s] MQTT connection refused: %s (check access code)", label, reason_code)
            return
        log.info("[%s] MQTT connected", label)
        on_connection_change(True)
        client.subscribe(f"device/{serial or '+'}/report")
        if serial:
            request_full_status()

    def on_disconnect(client, userdata, flags, reason_code, properties):
        log.warning("[%s] MQTT disconnected: %s (will reconnect)", label, reason_code)
        on_connection_change(False)

    def on_message(client, userdata, message):
        # An exception here would kill the MQTT thread, so nothing may escape.
        nonlocal serial
        try:
            if not serial:
                serial = message.topic.split("/")[1]
                printer["serial"] = serial  # visible to the caller
                log.info("[%s] detected the printer's serial number", label)  # the value is a secret
                request_full_status()
            event = tracker.feed(json.loads(message.payload))
            if event:
                log.info("[%s] print %s: %s", label, event.kind, event.print_name)
                on_event(event)
        except Exception:
            log.exception("[%s] could not handle MQTT message", label)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.connect_async(printer["ip"], 8883, keepalive=60)
    client.loop_start()
    return client
