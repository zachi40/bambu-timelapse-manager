# Bambu Timelapse Manager

Saves the timelapse videos of Bambu Lab printers and shows them in a web app. Runs as one
Docker container.

![The video library](docs/screenshots/library.png)

| Printers | Dark mode |
|---|---|
| ![The printers page, with a print in progress](docs/screenshots/printers.png) | ![The video library in dark mode](docs/screenshots/library-dark.png) |

- Follows each printer (MQTT) and saves the timelapse when a print ends
- Files are named `<printname>_<dd-mm-yy>_<event>`, for example `benchy_26-11-26_completed.mp4`,
  in one folder per printer
- Web app: video library with search and filters, download one video or many as a ZIP,
  printer management, activity log, options, light and dark mode, English and Hebrew
- Also reads the internal storage of newer printers, which their FTPS service does not show
  (see [Internal storage](#internal-storage))
- Notifications by email, Telegram, WhatsApp and webhooks, with the video attached where the
  channel supports it (see [Notifications](#notifications))
- An HTTP API with access tokens and an MCP server, so scripts and AI agents can copy the
  videos out (see [Taking the files to other apps](#taking-the-files-to-other-apps))
- Keeps its data in a local SQLite file, or in a PostgreSQL or MySQL/MariaDB server
  (see [Database](#database))
- A video is deleted from the printer only if you turn that option on, and only after the
  download was checked

Based on the idea of [Yury-MonZon/timelapse_downloader](https://github.com/Yury-MonZon/timelapse_downloader).

This is a community project. It is not affiliated with or endorsed by Bambu Lab.

## Printers

Tested with an **H2C** and a **P2S**. Other Bambu Lab printers that can be reached on the
local network with an access code (X1, P1 and A1 series) use the same connections and should
work, but were not tested.

The app talks to the printer directly on your network: MQTT (port 8883) for print events,
FTPS (port 990) for the files and, on newer printers, Bambu's file channel (port 6000). It
does not use the Bambu cloud. You need the printer's IP address and its access code; both are
on the printer screen, under Settings.

## Start

You need Docker. Make a folder, and in it a file `docker-compose.yml`:

```yaml
services:
  timelapse:
    image: ghcr.io/zachi40/bambu-timelapse-manager:latest
    container_name: bambu-timelapse
    restart: unless-stopped
    environment:
      - TZ=Asia/Jerusalem   # your time zone, used for the dates in the file names
    ports:
      - "8080:8080"
    volumes:
      - ./timelapse:/timelapse   # the saved videos, one folder per printer
      - ./data:/data             # the database, its key and thumbnails
```

Then start it:

```
docker compose up -d
```

Open <http://localhost:8080> (or `http://<the computer's IP>:8080` from another device). The
first time, a setup wizard asks for:

1. **Account**: the admin user name and password
2. **Printers**: name, IP address and access code
3. **Saving options**: which prints to save, keep or delete on the printer, convert or not

Finish the wizard right after the first start: until an account exists, anyone who can open
the page can create it.

To update to a newer version:

```
docker compose pull
docker compose up -d
```

To build the image yourself, clone this repository, put `build: .` in place of the `image:`
line of its `docker-compose.yml`, and start with `docker compose up -d --build`.

Data is kept in two folders next to `docker-compose.yml`:

| Folder | Content |
|---|---|
| `timelapse/` | The videos, one folder per printer |
| `data/` | The database (user, printers, options, activity), its key and thumbnails |

## Security

The app is made for your home network:

- It serves plain HTTP, with one admin account. A wrong password is answered slowly, but there
  is no lockout after repeated attempts.
- **Do not forward its port to the internet.** To reach it from outside, use a VPN (for
  example WireGuard or Tailscale), or put it behind a reverse proxy that adds HTTPS.
- The printers use self-signed certificates, so the connections to them are encrypted but the
  certificate cannot be verified. This is the same for every tool that talks to a printer on
  the local network.

## Secrets

The printers' access codes and serial numbers, and the passwords and tokens of the notification
channels, are stored encrypted in the database. They are never sent to the browser and never
written to the log. Account passwords and API tokens are stored only as hashes.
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
For PostgreSQL, for example:

```
sudo -u postgres psql -c "CREATE USER timelapse WITH PASSWORD 'choose-a-password';"
sudo -u postgres psql -c "CREATE DATABASE timelapse OWNER timelapse;"
```

Two things to know about the URL:

- `dbhost` is the address of the database server as the container sees it. Inside the
  container `localhost` is the container itself, so use the server's IP address, or the
  service name when the database runs in the same `docker-compose.yml`.
- Characters such as `@`, `:` and `/` in the password must be URL-encoded (`@` becomes `%40`).

Keep the `./data` volume also with a database server: the encryption key (`data/secret.key`)
and the thumbnails stay there. The same secrets rules apply — access codes and tokens are
stored encrypted — so the app still needs `TLM_SECRET_KEY` (or the `data/secret.key` file)
wherever it runs.

### Moving from SQLite to a server

The one-off migration copies every table of `data/app.db` onto the server and keeps the
encrypted secrets as they are. It is inside the image.

1. Stop the app, so the SQLite file does not change during the copy, and back up `data/`:

   ```
   docker compose stop timelapse
   cp -a ./data ./data-backup
   ```

2. Run the migration with the URL of the server database:

   ```
   docker compose run --rm -e TLM_DATABASE_URL=postgresql://user:password@dbhost:5432/timelapse timelapse python migrate_to_server.py
   ```

   It prints how many rows it copied from each table and ends with `Done`.

3. Add the same `TLM_DATABASE_URL` under `environment` in `docker-compose.yml` and start the
   app again with `docker compose up -d`.

If the app was already started once with `TLM_DATABASE_URL`, it has indexed the videos folder
into the server database, and the migration stops with *The target already holds data*. Add
`--replace` to the end of the command in step 2: it empties the tables on the server first.
It does not touch the video files or the SQLite file.

The SQLite file stays where it is, so to go back, remove `TLM_DATABASE_URL` and start the app
again. Because the secrets are copied encrypted, the app must keep using the same
`TLM_SECRET_KEY` / `secret.key` as before.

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

Its defaults are not the ones of the web app. Without flags it **deletes each video from the
printer** after the download was checked, and converts it with ffmpeg at `--speed 0.3`. Add
`--do-not-delete` to keep the videos on the printer and `--no-make-streamable` to keep them
exactly as the printer made them.

## Development

```
git clone https://github.com/zachi40/bambu-timelapse-manager.git
cd bambu-timelapse-manager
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
