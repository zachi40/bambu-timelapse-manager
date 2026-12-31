"""MCP server for the Bambu Timelapse Manager.

Lets an AI agent (Claude Desktop, Claude Code, or any MCP client) browse the
video library and copy timelapse files out to the local machine, by talking to
the manager's HTTP API with an API token.

It needs two things, both from the environment:

    TLM_URL     base URL of the running manager, e.g. http://192.168.1.5:8080
                (default: http://localhost:8080)
    TLM_TOKEN   an API token created in the app, under Settings -> API access

Run it directly (stdio transport, which is what MCP clients expect):

    TLM_URL=http://localhost:8080 TLM_TOKEN=tlm_xxx python mcp_server.py

Its only dependency beyond the standard library is the MCP SDK:

    pip install -r requirements-mcp.txt

Tools it exposes:
    list_printers        the printers the manager knows, with live status
    list_timelapses      search/list videos (filter by printer, result, text, date)
    get_timelapse        one video's details
    download_timelapse   copy one video file to a path on this machine
    download_matching    copy every video that matches a filter into a folder
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

try:
    from mcp.server.mcpserver import MCPServer as _Server   # mcp >= 2.x
except ModuleNotFoundError:
    from mcp.server.fastmcp import FastMCP as _Server       # mcp 1.x

BASE_URL = os.environ.get("TLM_URL", "http://localhost:8080").rstrip("/")
TOKEN = os.environ.get("TLM_TOKEN", "").strip()
PAGE_SIZE = 200  # the most videos the manager's API returns in one request

mcp = _Server("bambu-timelapse-manager")


# --- talking to the manager's HTTP API ---------------------------------------

class ApiError(Exception):
    """A problem reaching the manager or a non-OK response, phrased for the user."""


def _request(method, path, params=None, want_json=True):
    if not TOKEN:
        raise ApiError("No API token. Set TLM_TOKEN to a token created in the app "
                       "(Settings -> API access).")
    url = BASE_URL + path
    if params:
        clean = {k: v for k, v in params.items() if v not in (None, "", False)}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
    req = urllib.request.Request(url, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        response = urllib.request.urlopen(req, timeout=30)  # noqa: S310 (user-configured URL)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        if e.code in (401, 403):
            raise ApiError("The manager rejected the token. Check TLM_TOKEN, and that the "
                           "token was not revoked.") from e
        raise ApiError(f"The manager answered {e.code} for {path}: {detail}") from e
    except urllib.error.URLError as e:
        raise ApiError(f"Cannot reach the manager at {BASE_URL}: {e.reason}. "
                       "Check TLM_URL and that the app is running.") from e
    if want_json:
        return json.loads(response.read().decode("utf-8"))
    return response  # caller streams the body (a file download)


def _filename_from_response(response, fallback):
    disposition = response.headers.get("Content-Disposition", "")
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', disposition)
    return urllib.parse.unquote(m.group(1)) if m else fallback


def _video_public(row):
    """A video row with a ready-to-use download URL added."""
    return {**row, "download_url": f"{BASE_URL}/api/videos/{row['id']}/file"}


# --- tools -------------------------------------------------------------------

@mcp.tool()
def list_printers() -> list:
    """List the printers the manager watches, with their live status and saved-video counts."""
    return _request("GET", "/api/printers")


@mcp.tool()
def list_timelapses(query: str = "", printer: str = "", result: str = "",
                    sort: str = "newest", limit: int = 60, offset: int = 0) -> dict:
    """Search the timelapse library.

    Args:
        query: text to look for in the print name (optional).
        printer: limit to one printer, by its name (optional).
        result: limit to one outcome: completed, failed, cancelled or imported (optional).
        sort: newest, oldest, largest or name.
        limit: how many to return (1-200).
        offset: how many to skip, for paging.

    Returns a dict with `videos` (each has a `download_url`), `matching`,
    `matching_bytes` and `total`.
    """
    data = _request("GET", "/api/videos", {
        "q": query, "printer": printer, "result": result,
        "sort": sort, "limit": max(1, min(limit, 200)), "offset": max(0, offset),
    })
    data["videos"] = [_video_public(v) for v in data.get("videos", [])]
    return data


@mcp.tool()
def get_timelapse(video_id: int) -> dict:
    """Details of one timelapse video, including its download URL."""
    return _video_public(_request("GET", f"/api/videos/{video_id}"))


@mcp.tool()
def download_timelapse(video_id: int, dest_path: str) -> dict:
    """Copy one timelapse video file to this machine.

    Args:
        video_id: the id of the video (from list_timelapses).
        dest_path: where to write it. May be a full file path, or a folder
            (existing, or ending with / or \\) in which the video keeps its own
            file name.

    Returns the absolute path written and the number of bytes.
    """
    response = _request("GET", f"/api/videos/{video_id}/file", {"download": 1}, want_json=False)
    target = dest_path
    if os.path.isdir(target) or dest_path.endswith(("/", "\\")):
        os.makedirs(target, exist_ok=True)
        target = os.path.join(target, _filename_from_response(response, f"timelapse_{video_id}.mp4"))
    else:
        parent = os.path.dirname(os.path.abspath(target))
        os.makedirs(parent, exist_ok=True)
    written = 0
    with open(target, "wb") as out:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
            written += len(chunk)
    return {"path": os.path.abspath(target), "bytes": written}


@mcp.tool()
def download_matching(dest_dir: str, query: str = "", printer: str = "", result: str = "",
                      limit: int = 200) -> dict:
    """Copy every timelapse that matches a filter into one folder on this machine.

    Args:
        dest_dir: the folder to write the files into (created if missing).
        query, printer, result: same filters as list_timelapses (all optional;
            with none, every video is copied, up to `limit`).
        limit: a safety cap on how many videos to copy (1-1000).

    Returns the folder and a list of the files written.
    """
    os.makedirs(dest_dir, exist_ok=True)
    wanted = max(1, min(limit, 1000))
    written, offset = [], 0
    # The API returns at most PAGE_SIZE videos per request, so ask page by page.
    while len(written) < wanted:
        page = min(PAGE_SIZE, wanted - len(written))
        listing = _request("GET", "/api/videos", {
            "q": query, "printer": printer, "result": result, "sort": "newest",
            "limit": page, "offset": offset,
        })
        videos = listing.get("videos", [])
        for video in videos:
            saved = download_timelapse(video["id"], dest_dir)
            written.append(saved["path"])
        offset += len(videos)
        if len(videos) < page:  # that was the last page
            break
    return {"folder": os.path.abspath(dest_dir), "count": len(written), "files": written}


if __name__ == "__main__":
    mcp.run()
