# Voice Memos connector

Reads the recordings that Voice Memos syncs to this Mac over iCloud. Each memo becomes an entry with the original audio as its attachment. It never changes or deletes a memo.

Retire this connector when the watch app exists.

## How it works

- Lists the memos from `CloudRecordings.db`, the Voice Memos database, which it opens read-only. Voice Memos can stay open.
- Leaves out memos in Recently Deleted
- Skips a memo, and tries it again on the next run, if:
  - its audio is not on this Mac, or the file is too small for its length (iCloud has not finished)
  - its file changed in the last hour (`SETTLE`), so that you have time to trim it
- Uploads the audio untouched (`.m4a`, or `.qta` for spatial and layered recordings)
- The memo's title becomes the filename of the attachment. The entry has no text and no tags. The worker adds the transcript later, but it doesn't add tags yet.
- Capture time is the memo's creation date in the database. The UTC offset is this Mac's local offset at that moment, so it is wrong for a memo you recorded in another time zone. The moment itself is still right.
- Posts with `source: vms` and `source_id` set to the memo's id, so re-runs do not duplicate
- If the returned entry already has an attachment, it does not upload the audio again

Two results of this:

- If you trim or rename a memo after its upload, the entry keeps the first version
- If you remove the audio from an entry but keep the memo in Voice Memos, the next run uploads the audio again. If you delete the whole entry, it stays deleted.

Apple does not document the database, so a macOS update can break this. The usual sign is a `no such column` error.

## Setup

- Turn on Voice Memos in iCloud settings, on the phone and on this Mac. Open Voice Memos on the Mac once so that it downloads the recordings.
- Give Terminal Full Disk Access: System Settings > Privacy & Security > Full Disk Access. Then restart Terminal. Without it, the script stops with `unable to open database file` or `authorization denied`.
- From `core/`, create a token: `venv/bin/python tokens.py create vms capture`
- Copy `config.yaml.smp` to `config.yaml` and fill it in:
  - `api` and `token`
  - `since`: a date such as `2026-12-01`. Older memos are left out. Leave it empty to bring in every memo.
- `config.yaml` is already in `.gitignore`. Make it readable only by you: `chmod 600 config.yaml`

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Check before the first real run

```
venv/bin/python vms.py --dry-run
```

This prints each memo's date, id, file type, and length, and whether a real run would upload or skip it. It doesn't print titles, and it sends nothing. It can't tell which memos are already uploaded, so it lists those as `upload` too.

Then run it for real:

```
venv/bin/python vms.py
```

## Run every 4 hours (crontab)

```
36 */4 * * * cd ~/Studio/somewhere/interfaces/vms && venv/bin/python vms.py
```

Cron needs its own Full Disk Access. In the same settings list, press +, then Cmd+Shift+G, and add `/usr/sbin/cron`. If it doesn't appear in the list, drag it there from Finder (Go > Go to Folder > `/usr/sbin`).
