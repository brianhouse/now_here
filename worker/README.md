# Worker

Does the slow work on new entries. It asks the API for entries that need work, runs the steps on them in order, and sends back the results. It talks only to the API, never to the database, and no audio or text leaves this Mac.

| Step | What it does |
|---|---|
| `photo.py` | reads the location and time from a photo. The entry then gets the photo's location, unless you set one yourself. |
| `pdf.py` | saves the text inside a PDF, so that search finds it. It skips reMarkable pages, which need OCR. |
| `transcribe.py` | transcribes recordings in English and Spanish, and labels the speakers |

OCR, tagging, and search by meaning come later. When a new step arrives, the worker also runs it on the entries that are already done.

## Setup

Needs Python 3.11 or newer, and a running API.

- From `core/`, create a token: `venv/bin/python tokens.py create worker read process`
- Copy `config.yaml.smp` to `config.yaml` and add the token. Git ignores that file. Make it readable only by you: `chmod 600 config.yaml`

```
python3 -m venv venv
venv/bin/pip install -U pip
venv/bin/pip install -r requirements.txt
```

The second line matters: pip 24.2 to 25.3 can't install `mlx-audio`.

## Run

```
venv/bin/python worker.py
```

It works through everything that is waiting, then stops. An entry must be left alone for a minute before the worker gets it.

The first transcription downloads the two models (about 4 GB), unless `transcription-test/` already did.

`crontab.smp` has a line that starts it when the Mac boots and runs it again every minute. Its log is `data/worker.log`. Don't also run it by hand then: two workers do the same work twice.

## Transcripts

- The transcript goes into the entry's text. A new paragraph starts when the speaker changes, and at least every 35 seconds.
- With more than one speaker, each paragraph starts with a label, such as `S01:`. The labels follow the order in which people first speak. They are not names, and `S01` in one recording is not `S01` in another.
- The times are stored with the attachment, not in the text.
- An entry with type `music` gets no transcript. A recording from Voice Memos has no type, so the worker transcribes it even if it is music.
- To transcribe an entry that was marked `music` by mistake, change its type and then reprocess it.

## If something fails

- The entry gets the status `failed`, with the step and the error. The worker leaves it alone until you retry it in the desktop app.
- If the worker stops halfway, the next run picks up the entry again, after all the others.
- If you edit an entry while the worker is busy with it, the worker does it again on a later run. It never overwrites your text.

## Change the model

Change `TRANSCRIBER` or `DIARIZER` in `transcribe.py`. The next run then transcribes every recording again. The new transcript replaces the one stored with the attachment, but the text in the entry stays as it is.

## Add a step

Write a file with three things, and add it to `STEPS` in `worker.py`:

- `MODEL`: the name to store with the results
- `wants(entry, attachment)`: true if the step handles this attachment
- `read(data)`: takes the file's bytes, and returns `kind`, `text`, and optionally `segments`. `photo.py` is the exception: it returns `location`, `time`, and `offset`
