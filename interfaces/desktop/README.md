# Desktop app

The web app for reading, writing, and searching entries, with its own small server.

The design decisions are in [CLAUDE.md](../../CLAUDE.md), under "Streams", "Editing and sync", and "Web app (laptop)".

## How it works

- `server.py` sends the app (the files in `static/`) to the browser
- The app sends every request to `/api` on that same server. The server adds the token from `config.yaml` and passes the request on to the API. The browser never sees the token.
- The API can be on this machine or another one. Only `api` in `config.yaml` changes.
- The server refuses:
  - any request for a host other than `localhost` or `127.0.0.1`
  - `/api` requests from other websites, or from other local servers
- New entries have `source: desktop`, and the browser's location if you allow it
- Unsaved text is kept in the browser (`localStorage`) until you save it, in case the browser crashes

**Don't make this server reachable from other machines.** It has no sign-in, so anyone who can reach it can read and change every entry. It needs a sign-in before you open it over Tailscale.

## Setup

- Copy `config.yaml.smp` to `config.yaml` and fill it in:
  - `api`: the real API (`http://localhost:8766/api`), or the stub (`http://localhost:8765/api`) to try things with invented entries
  - `token`: a `write` token for the real API. The stub needs none.
- `config.yaml` is already in `.gitignore`. Make it readable only by you: `chmod 600 config.yaml`
- Python 3.11 or newer

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Run

Start the [API](../../README.md#start-and-stop) or the [stub](../../stub/README.md) first. Then, in another terminal:

```
cd ~/Studio/somewhere/interfaces/desktop
venv/bin/uvicorn server:app --port 8767
```

Open http://localhost:8767. The [stub README](../../stub/README.md#using-the-app) lists the controls and keyboard shortcuts.

## Files

- `server.py`: sends the app, and passes requests on to the API
- `static/index.html`: the page
- `static/style.css`: how it looks
- `static/app.js`: the sidebar, streams, editing, drafts, and shortcuts
- `static/api.js`: the API calls. `app.js` also makes one itself, to save when you close the tab
- `static/render.js`: draws entry text as markdown or plain text, and places the cursor where you click
- `static/vendor/marked.esm.js`: the markdown library
