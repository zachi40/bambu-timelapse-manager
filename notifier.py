"""Deliver print events to the user's notification channels.

Channels (configured in the app, stored in the database):
  - email     SMTP; attaches the video when it is small enough
  - telegram  a bot message; uploads the video when asked and it fits
  - whatsapp  Meta WhatsApp Cloud API (text only)
  - webhook   an HTTP POST with a JSON body and custom headers

dispatch() never raises: a channel that fails is logged and the others still
run, so a broken channel can never stop the watcher. For the saved-video event
the caller can run it synchronously to learn whether the video was delivered
(used to decide whether to keep the local file).
"""
import asyncio
import json
import logging
import os
import smtplib
import ssl
import threading
import urllib.request
from email.message import EmailMessage

import store

log = logging.getLogger("timelapse.notify")

TELEGRAM_MAX_BYTES = 49 * 1024 * 1024   # bots cannot send files larger than ~50 MB
EMAIL_MAX_BYTES = 20 * 1024 * 1024       # most mail servers reject larger attachments
HTTP_TIMEOUT = 20
WHATSAPP_API_VERSION = "v21.0"


# --- which event a notification kind belongs to ------------------------------

def event_for(kind, data):
    """The channel event type for an in-app notification kind, or None to skip channels."""
    if kind == "video_saved":
        return "completed" if data.get("result") == "completed" else "failed"
    return {
        "print_ended": "failed",
        "video_missing": "alert",
        "import_finished": "import",
        "import_failed": "alert",
        "file_access_failed": "alert",
        "file_access_backup": "alert",
        "file_access_restored": "alert",
    }.get(kind)


# --- the human-readable message ----------------------------------------------

def build_message(kind, printer, data):
    """A (title, body) pair in plain English for a notification kind."""
    who = printer or "A printer"
    name = data.get("name") or "a print"
    result = data.get("result") or ""
    count = data.get("count")
    messages = {
        "print_ended": (f"\u26a0\ufe0f Print {result}",
                        f"{who}: \u201c{name}\u201d {result}. No timelapse was saved."),
        "video_missing": ("\u26a0\ufe0f No timelapse video",
                          f"{who}: \u201c{name}\u201d {result}, but no timelapse video was found."),
        "import_finished": ("\U0001f4e5 Import finished",
                            f"{who}: imported {count} video(s) from the printer."),
        "import_failed": ("\u274c Import failed",
                          f"{who}: the import did not finish."),
        "file_access_failed": ("\u274c Printer file access failed",
                               f"{who}: the printer's file service is not answering."),
        "file_access_backup": ("\u2139\ufe0f Using the backup file channel",
                               f"{who}: FTP is not answering; reading files over port 6000."),
        "file_access_restored": ("\u2705 Printer file access restored",
                                 f"{who}: the file service is answering again."),
    }
    if kind == "video_saved":
        if result == "completed":
            return ("\u2705 Timelapse saved", f"{who}: \u201c{name}\u201d completed.")
        return (f"\u26a0\ufe0f Print {result}",
                f"{who}: \u201c{name}\u201d {result}. Timelapse saved.")
    return messages.get(kind, ("Timelapse Manager", f"{who}: {kind}"))


# --- per-channel senders -----------------------------------------------------
# Each takes (config, ctx, include_video) and returns True when it sent the
# video file, False when it sent only text. It may raise on failure.

def _text(ctx):
    return f"{ctx['title']}\n{ctx['body']}" if ctx["body"] else ctx["title"]


async def _telegram_async(config, ctx, include_video):
    from telegram import Bot

    video_path = ctx["video_path"]
    async with Bot(token=config["bot_token"]) as bot:
        if include_video and video_path and os.path.getsize(video_path) <= TELEGRAM_MAX_BYTES:
            with open(video_path, "rb") as video:
                await bot.send_video(chat_id=config["chat_id"], video=video,
                                     caption=_text(ctx), supports_streaming=True)
            return True
        await bot.send_message(chat_id=config["chat_id"], text=_text(ctx))
        return False


def _send_telegram(config, ctx, include_video):
    return asyncio.run(_telegram_async(config, ctx, include_video))


def _send_email(config, ctx, include_video):
    message = EmailMessage()
    message["Subject"] = ctx["title"]
    message["From"] = config["mail_from"]
    message["To"] = config["mail_to"]
    message.set_content(f"{ctx['title']}\n\n{ctx['body']}")
    video_sent = False
    video_path = ctx["video_path"]
    if include_video and video_path and os.path.getsize(video_path) <= EMAIL_MAX_BYTES:
        with open(video_path, "rb") as f:
            message.add_attachment(f.read(), maintype="video", subtype="mp4",
                                   filename=os.path.basename(video_path))
        video_sent = True

    host = config["host"]
    port = int(config.get("port") or 587)
    security = config.get("security", "starttls")
    username = config.get("username") or ""
    password = config.get("password") or ""

    def login_and_send(server):
        if username:
            server.login(username, password)
        server.send_message(message)

    if security == "ssl":
        with smtplib.SMTP_SSL(host, port, timeout=HTTP_TIMEOUT,
                              context=ssl.create_default_context()) as server:
            login_and_send(server)
    else:
        with smtplib.SMTP(host, port, timeout=HTTP_TIMEOUT) as server:
            if security != "none":
                server.starttls(context=ssl.create_default_context())
            login_and_send(server)
    return video_sent


def _send_whatsapp(config, ctx, include_video):
    # The Cloud API cannot attach our local file (it needs a public URL), so
    # WhatsApp is text only; the body still says a video was saved.
    url = (f"https://graph.facebook.com/{WHATSAPP_API_VERSION}"
           f"/{config['phone_number_id']}/messages")
    payload = {"messaging_product": "whatsapp", "to": config["to"],
               "type": "text", "text": {"preview_url": False, "body": _text(ctx)}}
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"Authorization": f"Bearer {config['access_token']}",
                 "Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=HTTP_TIMEOUT).read()  # noqa: S310 (fixed Meta URL)
    return False


def _send_webhook(config, ctx, include_video):
    payload = {
        "event": ctx["event_type"],
        "kind": ctx["kind"],
        "printer": ctx["printer"],
        "title": ctx["title"],
        "message": ctx["body"],
        "timestamp": store.now_iso(),
        "data": ctx["data"],
    }
    if include_video and ctx["video_path"]:
        payload["video"] = {"filename": os.path.basename(ctx["video_path"]),
                            "size": os.path.getsize(ctx["video_path"])}
    headers = {"Content-Type": "application/json"}
    for header in config.get("headers", []):
        if header.get("name"):
            headers[header["name"]] = header.get("value", "")
    req = urllib.request.Request(
        config["url"], data=json.dumps(payload).encode(),
        method=(config.get("method") or "POST").upper(), headers=headers)
    urllib.request.urlopen(req, timeout=HTTP_TIMEOUT).read()  # noqa: S310 (user-configured URL)
    return False


SENDERS = {
    "email": _send_email,
    "telegram": _send_telegram,
    "whatsapp": _send_whatsapp,
    "webhook": _send_webhook,
}


# --- dispatch ----------------------------------------------------------------

class DispatchResult:
    def __init__(self):
        self.video_channels = 0    # channels asked to include the video
        self.video_delivered = 0   # of those, how many actually sent it

    @property
    def video_delivered_all(self):
        return self.video_channels > 0 and self.video_delivered == self.video_channels


def send_one(channel, ctx):
    """Send one already-built message to one channel. Returns (ok, video_sent)."""
    include_video = channel["include_video"] and bool(ctx["video_path"])
    try:
        video_sent = SENDERS[channel["type"]](channel["config"], ctx, channel["include_video"])
        return True, bool(video_sent)
    except Exception as e:
        log.error("notification to channel '%s' (%s) failed: %s",
                  channel["name"], channel["type"], e)
        return False, False


def _run(event_type, kind, printer, data, video_path):
    result = DispatchResult()
    try:
        channels = store.channels_for_event(event_type)
    except Exception:
        log.exception("could not load notification channels")
        return result
    if not channels:
        return result
    title, body = build_message(kind, printer, data)
    ctx = {"event_type": event_type, "kind": kind, "printer": printer, "data": data,
           "title": title, "body": body, "video_path": video_path}
    for channel in channels:
        wants_video = channel["include_video"] and bool(video_path)
        if wants_video:
            result.video_channels += 1
        ok, video_sent = send_one(channel, ctx)
        if ok:
            log.info("sent '%s' to channel '%s' (%s)", event_type, channel["name"], channel["type"])
        if wants_video and video_sent:
            result.video_delivered += 1
    return result


def dispatch(event_type, *, kind, printer, data, video_path=None, sync=False):
    """Send an event to every channel subscribed to it.

    sync=False (default) runs in a background thread and returns None, so a slow
    channel never blocks the caller. sync=True runs now and returns a
    DispatchResult (used for the saved-video retention decision).
    """
    if not event_type:
        return None
    if sync:
        return _run(event_type, kind, printer, data, video_path)
    threading.Thread(target=_run, args=(event_type, kind, printer, data, video_path),
                     daemon=True, name=f"notify-{event_type}").start()
    return None
