# Notes connector

Reads the "Notes" folder in Notes.app. Each old note becomes an entry, with its inline images as attachments. Then the connector deletes the note. Replaces `connectors/notes.scpt` and `connectors/notes.sh`.

Retire this connector when the iOS app exists.

## How it works

- Python runs two tiny JXA scripts through `osascript`: one lists notes, one deletes a note
- Takes only notes in the folder "Notes" that were created more than 14 days ago (`DAYS`)
- Skips notes titled "New Note" and notes whose titles start with "PIN"
- Title words become tags
- Content is the note's HTML body as plain text. List items become `- ` lines. The title line is removed.
- Inline images (base64 `data:` URIs in the HTML body) are uploaded as attachments
- Capture time is the note's creation time. The UTC offset is this Mac's local offset at that moment.
- Posts with `source: notes` and `source_id` set to the note's Notes id (`x-coredata://.../ICNote/p...`)
- If the returned entry already has attachments, it does not upload the images again
- After a successful post, it deletes the note (to Recently Deleted)
- It keeps the note if Notes reports more attachments than it found inline images (for example, drawings, scans or PDFs). Delete these by hand after you check the entry.
- If a post fails, it keeps the note for the next run

## Check before the first real run

```
venv/bin/python notes.py --dry-run
```

This prints each note's id, its content length, how many of its attachments are inline images, and whether a real run would delete it. It posts nothing and deletes nothing.

## Setup

- Copy `config.yaml.smp` to `config.yaml` and fill it in:
  - `api`: the sample has the real API. For the stub, use `http://localhost:8765/api`. If it is empty, the script uses the stub.
  - `token`: a `capture` token. The stub needs none.
- `config.yaml` is already in `.gitignore`. Make it readable only by you: `chmod 600 config.yaml`
- The first run asks for permission to control Notes. Cron needs the same permission. The old cron job already had it, but the new one may ask again.

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Run every 4 hours (crontab)

```
31 */4 * * * cd ~/Studio/somewhere/interfaces/notes && venv/bin/python notes.py
```
