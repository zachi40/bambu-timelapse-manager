# Bambu Timelapse Manager

Saves the timelapse videos of Bambu Lab printers and shows them in a web app. Runs as one
Docker container.

- Follows each printer (MQTT) and saves the timelapse when a print ends
- Files are named `<printname>_<dd-mm-yy>_<event>`, for example `benchy_26-11-26_completed.mp4`,
  in one folder per printer
- Web app: video library with search and filters, download one video or many as a ZIP,
  printer management, activity log, options, light and dark mode, English and Hebrew
- A video is deleted from the printer only if you turn that option on, and only after the
  download was checked

Based on the idea of [Yury-MonZon/timelapse_downloader](https://github.com/Yury-MonZon/timelapse_downloader).

## Start

```
docker compose up -d --build
```

Open <http://localhost:8080>. The first time, a setup wizard asks for:

1. **Account**: the admin user name and password
2. **Printers**: name, IP address and access code (both are on the printer screen, under
   Settings)
3. **Saving options**: which prints to save, keep or delete on the printer, convert or not

To use the ready-made image instead of building it, replace `build: .` in
`docker-compose.yml` with:

```
image: ghcr.io/zachi40/bambu-timelapse-manager:latest
```

and start with `docker compose up -d`.

Data is kept in two folders next to `docker-compose.yml`:

| Folder | Content |
|---|---|
| `timelapse/` | The videos, one folder per printer |
| `data/` | The database (user, printers, options, activity), its key and thumbnails |

## Secrets

The printers' access codes and serial numbers, and the Telegram bot token, are stored
encrypted in the database. They are never sent to the browser and never written to the log.
To change a printer's name, IP address or access code, use **Edit** on the Printers page.

The encryption key is the file `data/secret.key`. Keep it with the database when you move or
back up the app; without it the access codes have to be typed in again. If you prefer to keep
the key outside the `data` folder, set `TLM_SECRET_KEY` in `docker-compose.yml` before the
first start. Anyone who has both the database and the key can read the secrets, because the
app itself needs them to connect to the printers.

## Database

By default the app keeps everything in a local SQLite file at `data/app.db` — nothing to set
up. To use a shared database server instead, set `TLM_DATABASE_URL` to its connection URL
(for example in `docker-compose.yml`). PostgreSQL and MySQL/MariaDB are supported:

```
TLM_DATABASE_URL=postgresql://user:password@dbhost:5432/timelapse
TLM_DATABASE_URL=mysql://user:password@dbhost:3306/timelapse
```

The server and its database must already exist; the app creates its tables on first start.
The same secrets rules apply — access codes and tokens are stored encrypted — so the app
still needs `TLM_SECRET_KEY` (or the `data/secret.key` file) wherever it runs.

To move the data you already have in SQLite onto a server, point `TLM_DATABASE_URL` at the
(empty) server database and run the one-off migration, which copies every table and keeps the
encrypted secrets as they are:

```
TLM_DATABASE_URL=postgresql://user:password@dbhost:5432/timelapse python migrate_to_server.py
```

Add `--replace` to wipe the target first. Because the secrets are copied encrypted, the target
app must use the same `TLM_SECRET_KEY` / `secret.key` as the SQLite source.

## Internal storage

Newer printers can save timelapses to their internal storage, which their file service (FTPS)
does not show. On printers that have Bambu's own file channel (port 6000) the app also looks
there: the printer card shows how many videos are on USB and on internal storage, new prints
are saved from either place, and Import copies both. The app does not delete videos from the
internal storage. The same channel is the backup when FTPS does not answer.

## Taking the files to other apps

Other programs can read the library and copy the videos out, over HTTP, without a browser
login. This is meant for a backup script, another media manager, or an AI agent that fetches
the files to a different system.

### 1. Create an access token

In the app, open **Settings → API access**, give the token a name and create it. The full
token is shown **once** — copy it then. You can revoke it at any time, which stops every app
that uses it.

### 2. Call the API with the token

Send the token in the `Authorization` header. The caller downloads the bytes and writes them
wherever it wants.

```bash
TOKEN=tlm_xxxxxxxx
BASE=http://localhost:8080

# List the videos (JSON). Filters: q, printer, result, sort, limit, offset.
curl -H "Authorization: Bearer $TOKEN" "$BASE/api/videos?limit=5"

# One video's details
curl -H "Authorization: Bearer $TOKEN" "$BASE/api/videos/42"

# Download one video file
curl -H "Authorization: Bearer $TOKEN" -OJ "$BASE/api/videos/42/file?download=1"

# Download many as one ZIP (by ids, or by the same filters as the list)
curl -H "Authorization: Bearer $TOKEN" "$BASE/api/videos/zip?printer=P2S" -o timelapses.zip
```

A token can read the library and download files. It **cannot** change settings, manage
printers, delete videos or change the account — those need a browser login.

### 3. MCP server (for AI agents)

`mcp_server.py` is a small [MCP](https://modelcontextprotocol.io) server so an AI agent (Claude
Desktop, Claude Code, or any MCP client) can browse the library and copy files to the machine
it runs on. It talks to the API above, so it needs the token and the manager's URL. It usually
runs **on the agent's machine**, not in the manager's container.

```bash
pip install -r requirements-mcp.txt
TLM_URL=http://192.168.1.5:8080 TLM_TOKEN=tlm_xxxxxxxx python mcp_server.py
```

Example entry for a client that launches MCP servers itself (e.g. Claude Desktop's
`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "bambu-timelapse": {
      "command": "python",
      "args": ["/path/to/mcp_server.py"],
      "env": { "TLM_URL": "http://192.168.1.5:8080", "TLM_TOKEN": "tlm_xxxxxxxx" }
    }
  }
}
```

It exposes these tools: `list_printers`, `list_timelapses`, `get_timelapse`,
`download_timelapse` (copy one file to a path) and `download_matching` (copy every video that
matches a filter into a folder).

## Options

The options in Settings are the flags of the command-line tool:

| Option in the app | Flag |
|---|---|
| Also save failed and cancelled prints | `--save-all-events` |
| Delete the video from the printer after it is saved | off = `--do-not-delete` |
| Convert the video with ffmpeg | off = `--no-make-streamable` |
| Use an NVIDIA GPU for the conversion | off = `--no-gpu` |
| Scale the video to 1920x1080 | `--upscale` |
| Frame-rate factor | `--speed` |
| Keep the video in the library after it was sent to a channel | `--keep-after-upload` |
| Import the videos on the printer (Printers page) | `--all` |

Printers that already make small `.mp4` files (H2, X1 and P2 series) do not need the conversion.

## Notifications

Under **Settings → Notification channels** you can send print events to as many channels as you
like, and choose which events each one receives. Channel types:

| Type | Sends | Can include the video? |
|---|---|---|
| **Email** | SMTP (host, port, STARTTLS/SSL, user, password, from/to) | Yes, attached if under ~20 MB |
| **Telegram** | a bot message to a chat or channel | Yes, uploaded if under ~49 MB |
| **WhatsApp** | Meta WhatsApp Cloud API (phone-number ID + access token) | No — text only |
| **Webhook** | an HTTP request with a JSON body and your own custom headers | No — the body names the file |

Events you can route per channel: **completed prints**, **failed or cancelled prints**,
**problems** (file-access or import errors) and **import finished**. Turn on *Attach the
timelapse video* to have that channel carry the file where its type supports it.

Secrets (passwords, tokens, webhook header values) are stored encrypted and are never sent back
to the browser; leave a secret field empty when editing to keep the saved value. Each channel
has a **Send test** button. When *Keep the video after it was sent* is off, a saved video is
removed locally only after it reached every channel set to include it.

WhatsApp note: the Cloud API sends text only and, outside a 24-hour window, may require an
approved message template to reach you.

## Command-line tool

The original command-line tool is still in the image and works without the web app. It reads
printers from a `config.json` file (see `config.json.example`). That file holds the access
codes in clear text, so the web app does not use it; create it only if you want the
command-line tool:

```
docker compose run --rm -v ./config.json:/config/config.json:ro timelapse python main.py --config /config/config.json --out /timelapse --last --do-not-delete
docker compose run --rm timelapse python main.py --help
```

## Development

```
pip install -r requirements.txt
uvicorn webapp:app --port 8080          # backend, serves frontend/dist if it was built
cd frontend && npm install && npm run dev   # UI with live reload, uses the backend on :8080
```

| File | Role |
|---|---|
| `ftp_client.py`, `tunnel_client.py`, `mqtt_watch.py`, `processing.py` | Printer file access (FTPS and port 6000), print events, ffmpeg conversion |
| `notifier.py` | Delivers events to the channels (email, Telegram, WhatsApp, webhooks) |
| `main.py` | Command-line tool and the watcher logic |
| `db.py` | Database backend: SQLite (default), PostgreSQL or MySQL via `TLM_DATABASE_URL` |
| `store.py`, `service.py`, `webapp.py` | Data access, background watchers, REST API |
| `migrate_to_server.py` | One-off copy of a SQLite database onto a PostgreSQL/MySQL server |
| `mcp_server.py`, `requirements-mcp.txt` | MCP server for AI agents (runs on the agent's machine, talks to the API) |
| `frontend/` | React UI |

## License

[MIT](LICENSE)
