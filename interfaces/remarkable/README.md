# reMarkable connector

Pulls the "Quick sheets" notebook from a reMarkable over USB. Each page becomes an entry with the page as a PDF attachment. The worker will do the handwriting OCR, but that step isn't built yet.

## How it works

- Finds the notebook over SSH and reads its page list, page tags, and page times
- Downloads the notebook as one PDF from the USB web interface, then splits it into pages
- A page tagged `cont` joins the page before it, so one entry can have several pages
- Blank pages (no `.rm` file) and deleted pages are skipped
- A page group is skipped until it has been untouched for an hour (`SETTLE`), so a half-written page or a missing `cont` page is not posted early
- Capture time is the first page's modification time; the UTC offset is New York's at that moment, whatever timezone the tablet or this machine is set to (`ZONE` in `remarkable.py`)
- Posts with `source: remarkable` and `source_id` set to the first page's id, so re-runs do not duplicate
- If the returned entry already has an attachment, it does not upload the PDF again

## Setup

- Turn on the USB web interface on the tablet: Settings > General > Storage > USB web interface. Each software update turns it off.
- Put an SSH key on the tablet, or use its root password (Settings > Help > Copyright and licenses, under GPLv3 Compliance)
- Copy `config.yaml.smp` to `config.yaml` and fill it in:
  - `api`: the sample has the real API. For the stub, use `http://localhost:8765/api`. If it is empty, the script uses the stub.
  - `token`: a `capture` token. The stub needs none.
  - `remarkable`: `password`, or leave it empty to use your SSH key
- `config.yaml` is already in `.gitignore`. Make it readable only by you: `chmod 600 config.yaml`

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Run every 4 hours (crontab)

```
0 */4 * * * cd ~/Studio/repa/interfaces/remarkable && venv/bin/python remarkable.py
```

If the tablet is not connected, it exits with "reMarkable not connected".
