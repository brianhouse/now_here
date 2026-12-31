# Email connector

Reads unread mail in the Fastmail inbox over IMAP. Each allowed message becomes an entry, with its attachments. Replaces `connectors/fastmail.py`.

## How it works

- Fetches unread messages in INBOX without marking them read
- Skips a message unless all of these are true:
  - The From address is in `addresses` (an exact match, not a substring)
  - It was sent to `to_address` (in the To line, not Cc or Bcc)
  - Fastmail's `Authentication-Results` header shows `spf=pass`, `dkim=pass`, and `dmarc=pass`
- Reads only the `Authentication-Results` headers at the top that a `messagingengine.com` server added (Fastmail splits its results across several). For each check, the first result wins, so a forged header lower down cannot turn a fail into a pass.
- Skipped messages stay unread, so each run logs them again
- Subject words become tags
- Content is the plain-text body, or the HTML body without tags if there is no plain text. Everything after a `--` line (the signature) is removed.
- If the subject contains "reMarkable", the words before `--` in the body become the tags, and the content is empty
- A `.txt` attachment (for example, from Highlighted) is added to the content without the Highlighted notices, and gets the tag `_highlighted`
- All other attachments are uploaded as they are
- Capture time is the `Date` header, with the sender's UTC offset
- Posts with `source: email` and `source_id` set to the `Message-ID` header
- If the returned entry already has attachments, it does not upload them again
- After a successful post, it marks the message read. If the post fails, the message stays unread for the next run.

## Setup

- Make a Fastmail app password with IMAP access
- Copy `config.yaml.smp` to `config.yaml` and fill it in:
  - `api`: the sample has the real API. For the stub, use `http://localhost:8765/api`. If it is empty, the script uses the stub.
  - `token`: a `capture` token. The stub needs none.
  - `imap`: host, username, and app password
  - `addresses`: allowed From addresses
  - `to_address`: the address that the journal receives mail on. Mail to any other address is skipped.
- `config.yaml` is already in `.gitignore`. Make it readable only by you: `chmod 600 config.yaml`

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Run every 4 hours (crontab)

```
25 */4 * * * cd ~/Studio/somewhere/interfaces/email && venv/bin/python fastmail.py
```
