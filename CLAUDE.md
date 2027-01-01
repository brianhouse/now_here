# repa

## Overview

This is a note-taking / second-brain system that House has used since 2005, upgrading and modifying along the way. The most recent revision ported to python and mongo around 10 years ago. It's currently run as a localhost server, with "connectors" to various platforms.


## Goal

We are going to create a next-generation version.
- shed the interface layer so that it is a pure json api that retrieves entries
- the old "connectors" become interfaces: separate clients of the API (reMarkable, Email, and Notes exist, tested against the stub), and the primary front end will become an app
- we are going to upgrade the mongo version so that we can use vector search / embeddings / free-text queries (also with improved ability to search by time and location)
- in addition to text, the image and PDF end points will be improved (with OCR for reMarkable PDFs), and an audio end point added geared toward Voice Memos on iOS and WatchOS.
- text (and OCR'd) entries should use markdown (or an enhanced markdown that includes the ability to have checkboxes)


## Decisions (2026-11-07)

### Project
- Named repa (decided 2026-12-31). It was now/here, and the rebuild was called somewhere. `now_here` and `nh` now mean the old system, except in entry links (see Internal links)
- Developed on the `somewhere` branch; the old system stays in use until the new one is ready, so no live compatibility is needed
- Deployment target is undecided (main laptop, dedicated machine, or AWS), so treat it as config
- Everything should run locally where possible, including AI (embeddings, auto-tagging, OCR, transcription) — no third-party AI APIs
- Network access (e.g. Tailscale) is out of scope for now; the API comes first

### Data and migration
- All existing entries migrate as-is, with no content conversion. The one exception is a place name that matches no place (see The transfer). The one later change is OCR text added to old reMarkable pages (see Text from attachments)
- Migration must preserve entry ids so existing internal links resolve
- Markdown is a display concern for new entries, not a backend transformation; each entry has a format flag, so migrated entries keep rendering as preformatted plain text
- Everything new is markdown, including text from interfaces; a migrated reMarkable page switches to markdown when OCR text is added, even if it already has typed text (decided 2026-12-26)
- Timestamps are currently naive local time stored as if UTC; the new system needs real timezone handling (at least a UTC offset per entry) so entry times line up with photo and voice-memo times, and migrated entries get a timezone from their location, or New York (see The transfer)

### The transfer (step 7, run 2027-01-01)
The transfer is the migration of the old now/here entries into repa. `core/transfer.py` does it.

What happened:
- The first run filled repa itself, after a backup, with no trial run on a copy (decided 2027-01-01). repa held only a few entries of its own, and `undo` can take the transferred ones out again
- 15,732 of the 15,733 entries came over, with 538 images and 354 PDFs. No files were missing. 89 photos had a location, and one place name matched no place
- The entry that failed is an empty record with no text, tags, or time, so it was left out. The script now treats missing text, tags, or history as empty, so a later run adds that entry
- 65 old files had no entry. 48 match a file that is in repa, 2 are blank, and the user deleted the entries of the other 15 on purpose. None were added

How the script works:
- `transfer.py` adds each old entry whose id isn't in repa yet, so a later run picks up new now/here entries. It doesn't pick up edits to old entries that are already in repa
- Transferred entries and places have a `transferred` field. `transfer.py undo` removes only those, with their files, versions, and pins. It asks first, and says how many have text that changed in repa since
- It prints the counts, and writes the lists of what to check to `data/transfer-DATE.txt`
- Old versions have the author `now_here`. An added place name has the author `transfer`
- The circle of a place covers its whole square, so it reaches a little past the edges. Where circles overlap, the nearest center counts
- A location that is neither a geohash of 12 characters nor a known place name goes into the text, like an unmatched place name

Decided 2026-12-31:
- Timezone: an entry gets the timezone of its location. An entry with no usable location gets `America/New_York`. The offset is the one that the timezone had on the entry's date. The clock time stays as the old system shows it, except on reMarkable pages
- reMarkable pages (`_remarkable` without `_email`): the stored time is UTC, so convert it to New York time. This can also change the date. The evidence is the user's spot check: many pages show 1 or 2 AM, but were likely written at 9 or 10 PM
- Emailed reMarkable pages (`_remarkable` and `_email`): keep the time from the email, with no UTC conversion
- Place names: an old place name is matched to a place without regard to case, extra spaces, or punctuation. Misspellings are not guessed
- A place name that matches no place goes at the start of the entry's text, on its own line with a blank line after it, so it isn't lost
- Geotagged photos: if an old photo has a location, its entry uses it, as for new entries (see Location)
- An old page with both `_remarkable` and `_email` gets source `remarkable`, so its handwriting gets OCR. repa then no longer shows that it came by email
- Images and PDFs: copy each old file into `data/files` as an attachment, with a thumbnail. The old files stay in place
- Save an added place name as a new version, because the old history only rebuilds from the text it was made for
- Each named square in `places.yaml` becomes a place with a point and a radius. Some names cover several squares, so several places can share a name
- An entry with no source marker gets source `desktop` (see Tagging)
- Order: back up repa, run the script, and compare the counts. The script only reads from the old system
- The script lists the unmatched place names, the missing files, and the files with no entry

Found in the old code (2026-12-31):
- Times: an entry typed in the browser has the Mac's clock time, or a time typed by hand. Its location came from the browser on the same Mac, so the two agree if the Mac's clock followed the travel
- Email, Notes, and reMarkable entries have no location unless they had a `place:` tag, and the old system dropped the UTC offset of emails and reMarkable pages. So they get New York, also when they were written elsewhere. Except on converted reMarkable pages, their clock time still shows as before, but the offset can be wrong
- Until April 2020, an entry with no location got a default place, in the same timezone as New York. Those can't be told apart from real locations
- Locations: the browser and `places.yaml` give geohashes of 12 characters. A name such as "greece" has only geohash letters, so the script checks the length too, and marks the unclear ones in its list
- Place names typed as `place:` tags were saved in lowercase, with `.` changed to `_`
- Files: `image` on an entry holds the file name without its extension, and `pdf` is true for a PDF. The file is `static/data/images/<last character of the name>/<name>.png`, or `.pdf`. An entry has one file at most
- Old images became PNGs, but the Pillow version in use since at least October 2022 (9.3.0) keeps the EXIF, so those can still have a location

Still to check, or to watch for:
- Winter reMarkable pages: they should be 5 hours late, and summer pages 4. If winter pages are 4 hours late too, the clock isn't on UTC
- Emailed reMarkable pages: look at a few, to see that their times are right
- A reMarkable page whose time was corrected by hand in the old system: the conversion shifted it again, and nothing on the entry marks it
- Edit history: its times come from the Mac's clock, also on reMarkable pages, so they get no UTC conversion

### Entries
- Version history is essential: keep the reverse-patch history (currently content only)
- Existing tags stay as-is; future tags are auto-generated, and can be created or edited by hand
- Auto-generated tags are distinguishable from manual ones, so they can be regenerated without clobbering manual edits

### Internal links
- Entries link to other entries by writing `repa/<entry_id>` in the content — always entry ids, never searches
- `nh/<entry_id>`, the form from now/here, keeps working, so old entries work unchanged (decided 2026-12-31)
- Upgrade: parse links on save, store them on the entry, and return backlinks
- Match `repa/<id>` and `nh/<id>` precisely rather than any `repa/` or `nh/` substring

### Streams
- Clicking an entry opens a stream: the entries that share enough of its tags, newest first. It falls between "any tag" and "all tags", and no tag is the primary one
- Each tag is weighted by rarity: a tag on thousands of entries (`music`, `now`) counts for little, and a tag on a dozen (`macrophones`, `grant`) counts for a lot. So one shared rare tag gets an entry in, and one shared common tag doesn't
- Auto-generated tags count for less than manual ones
- No AI, so a stream is predictable, and each entry in it can show which tags pulled it in
- A stream depends on which entry was clicked, so two entries from the same project with slightly different tags give slightly different streams; the tags in the stream's header make that visible
- The threshold still needs tuning against real data (`RARE_SHARE` and `AUTO_FACTOR` in `core/lists.py`)
- Not built: a separate "related" view by similarity of meaning (embeddings). It would join entries with different tags, but it is less predictable, so it may not belong in the stream itself

### The API directly supports
- Create, edit, and delete an entry
- Get a single entry (its own page, as opposed to a list)
- Get an entry's edit history
- List recent entries, and search
- Changes since a given point, for sync
- The full endpoint list is in `API.md`

### API requirements
- The list endpoint returns lightweight summaries (id, time, preview text, tags, attachment types, thumbnail, and pinned), not full content, embeddings, or history
- Cursor-based pagination by time and id, so the list stays stable as new entries arrive
- Keyword search finds each word anywhere in the text or the tags, also inside longer words, by scanning the entries in Mongo; so it finds a new entry right away, and it works while `mongot` is down. Ranked full-text search and snippets come with search by meaning, in step 8 (built 2026-12-27)
- Search results will include snippets: highlighted matches from full-text search; vector-only matches fall back to the opening lines
- Pins are one ordered list of entries and searches that can be reordered by hand; recents leave out pinned entries, and clients show the pins above them (decided 2026-12-25)
- Metadata changes (pin, tags, and location) are separate from content edits: no version check, last write wins, and no history entry
- Thumbnails (images and PDF first pages) are derivatives that the API makes during the upload, so that they need no worker; a file that can't be read gets none (decided 2026-12-25)
- Attachments are served with HTTP range support so audio can seek and stream (Starlette's `FileResponse` does this)
- Edit history is paginated, newest first, and only `/entries/{id}/history` returns it (decided 2026-12-25)
- Clients learn about worker results (tags, transcripts, and OCR) and edits from other devices by polling "changes since"
- Entries have a type, which routes them through the workers: text, plus for audio music, self-talk, Teo, conversation, or to-do; an audio type comes from a spoken tag or a confirmed worker guess (see Voice Memos)
- Each entry has a `source` that names the interface it came in through: `desktop` (the web app), `mobile` (the iOS app), `vms` (Voice Memos), `email`, `notes`, or `remarkable` (decided 2026-12-26)
- Each entry stores its source id (Voice Memo id, email Message-ID, or reMarkable page id) as an opaque string, in its source's own format; a unique index on source plus source id (only for entries that have a source id) means re-running a connector or retrying an upload never duplicates, and ids from different sources can't clash
- Clients supply capture time with its UTC offset; the API uses that, not ingest time
- The worker can send email (SMTP settings in config), for to-dos
- Long audio (meetings) is transcribed in chunks
- Search filters by time range, place, tags, type, source, and whether an entry has attachments, plus "entries similar to this one"
- Source filter: `source:remarkable` in the search text, so it also works as a stream and as a pinned search, and a menu in a stream's filters. The menu alone isn't enough, because a stream starts from an entry or a search (built 2027-01-01)
- Search defaults to hybrid (keyword plus meaning); quoted phrases match exactly; mode is an optional override; if embeddings are unavailable, it falls back to keyword and says so
- Attachments can be added to and removed from an existing entry, and fetched with their thumbnails; the request size limit allows hour-long audio (about 60 MB)
- Every content change is a full content edit; the API has no append or checklist operations for now, since no client needs them (decided 2026-12-25)
- Checklists use GitHub-flavored task lists (`- [ ]` and `- [x]`), so the server can parse them reliably
- Trash: list soft-deleted entries and restore one
- Tags: list with counts (for autocomplete and a tag cloud), and rename or merge
- Places: create, edit, and delete
- Each entry has one processing status: queued, running, done, or failed; a failure names the step and the error; a failed entry can be reprocessed from that step (or fully, e.g. after a model change); the worker doesn't retry a failed entry by itself (built 2026-12-30)
- "Changes since" includes soft deletes, metadata changes, worker results, and processing status changes
- Times are returned in UTC plus a UTC offset, which comes from the entry's location if it has one (see Location)
- Lists include place names (a lookup per entry, or a cached place id refreshed when places change)

### Authentication (proposed)
- Nothing is exposed beyond localhost yet, but token auth is built in from the start, so nothing changes when it goes on the network
- One token per interface (web app, iPhone, watch, each connector, and each Shortcut), stored hashed, sent as `Authorization: Bearer`, and individually revocable
- The token names the interface, and each version in the history records the name of the token that made it (decided 2026-12-25)
- Four scopes: `read` (read-only), `capture` (create entries and attachments, nothing else), `process` (find unprocessed entries and write worker results, nothing else; proposed 2026-12-25), and `write` (everything); a token can hold more than one
- `capture` for the watch and connectors, so a leaked token can add junk but can't read, edit, or delete (creating an entry returns only its id and attachments to a `capture` token; decided 2026-12-25); `write` for the web and iOS apps; `read` plus `capture` for the assistant (it can save an answer as a new entry, but never edits); `read` plus `process` for workers
- If watch voice commands ever apply automatically, the assistant needs a narrow extra permission; append and checklist routes could come back for that, so it never gets full `write`
- Email ingestion checks that the sender passed SPF, DKIM, and DMARC (Fastmail's `Authentication-Results` header), not just the From address, which is easy to forge
- The desktop app has its own small server; the browser talks only to that server, which adds the token from its `config.yaml` and passes each request on to the API, so the token never reaches the browser (decided 2026-12-26; replaces the session cookie)
- The desktop server listens only on localhost and refuses requests from other websites (it checks `Host`, `Sec-Fetch-Site`, and `Origin`); it has no sign-in, so it needs one before it is opened over Tailscale
- Tokens are created and revoked with a CLI script, not through the API
- Network: Tailscale Serve (tailnet only), which provides HTTPS certificates (iOS requires HTTPS) and identity headers; tokens are still required
- Tailscale Funnel (a public URL) only for a device that can't join the tailnet, likely a cellular watch away from the phone (no watchOS Tailscale client found); Funnel has no auth of its own, so tokens are the protection there

### Stack
- FastAPI, JSON only
- MongoDB Community with `mongot` for full-text and vector search
- Mongo's automated embedding is out: it sends text to Voyage AI's hosted API
- Ollama as the local model server (HTTP on `localhost:11434`): a vision model for OCR, an embedding model, a chat model for tagging, and the assistant's reasoning model
- The API process uses a model only for query embeddings, and falls back to keyword search without it; the worker uses the processing models; the assistant (an interface) uses the reasoning model
- Transcription runs in-process in the worker, with no separate service
- Transcription models are swappable behind one function returning text, timestamped segments, and the model name; the model name is stored with each transcript
- The transcription model is Cohere Transcribe 2, with Nemotron 3 Diarization to tell speakers apart; both run through `mlx-audio` (decided 2026-12-30, after a test on real memos in `transcription-test/`)
- Cohere takes no name hints, so a name like "Teo" can come out wrong; accepted (decided 2026-12-30)
- Only English and Spanish matter, and up to four speakers is enough (decided 2026-12-30)
- Four processes: API, worker, Ollama, and Mongo (with `mongot`)
- `mongot` is Linux only (confirmed in MongoDB's docs), so `mongod` and `mongot` both run in containers under OrbStack (decided 2026-12-16); the new Mongo uses host port 27018, beside the old one on 27017
- `mongot` needs `mongod` to run as a replica set, on MongoDB 8.3 or later (confirmed in MongoDB's docs, 2026-12-25); one node is enough, and transactions need a replica set too
- Ollama and the workers run natively, because containers on a Mac get no GPU; workers talk only to the API
- Core setup: `db.py` holds the client and an `ensure_indexes()` that a FastAPI lifespan calls at startup; indexes are unique `source` plus `source_id`, 2dsphere on `location`, time, and tags
- The `source` plus `source_id` index is partial: it covers only entries that have a `source_id`. A plain unique index would reject the second desktop entry, because Mongo indexes a missing field as null (proposed 2026-12-25)

### Files
- Text and metadata live in Mongo; originals (images, PDFs, and audio) live on disk
- Originals are stored untouched (HEIC, m4a, and PDF as uploaded; the old system converted images to PNG), with derivatives generated alongside
- Derived text (OCR and transcripts) is stored on its attachment, and is also added to the entry's content (see Text from attachments); embeddings are stored on the entry; the files remain the source and can be reprocessed
- An entry can have multiple attachments, each with its own id, type, and filename
- All data lives in one gitignored `data/` folder in the repo root (decided 2026-12-16):
  - `data/mongo`: the `mongod` database files, bind-mounted into the container
  - `data/mongot`: the `mongot` search and vector indexes, rebuildable from Mongo
  - `data/files`: `originals/` and `thumbnails/`, both named by attachment id; removing an attachment from an entry leaves its file on disk
  - `data/backup`: dumps from the backup routine (see Backups)
- The files path stays configurable, so S3 is a later swap
- `git clean -fdx` deletes `data/`, so never run it here
- Files are served through the API, not as static files
- Backups must cover files as well as the database (see Backups)

### Processing pipeline
- The API saves the entry immediately and marks it queued; workers do the slow work
- Workers are separate local clients of the API, not part of the core: they talk only to the API, never to Mongo
- One worker program in `worker/` at the repo root, with no subfolders (decided 2026-12-27; `worker.py`, `pdf.py`, and `transcribe.py` built 2026-12-30, `photo.py` 2026-12-31, the other steps not yet): `worker.py` finds entries and runs the steps in order, with one file per step (`photo.py`, `pdf.py`, `ocr.py`, `transcribe.py`, `tag.py`, and `embed.py`), one `config.yaml` (`api` and `token`), and one `venv`. The steps depend on each other: tagging a recording needs its transcript first
- Worker steps: photo location and time (Pillow), PDF text extraction (PyMuPDF), OCR for reMarkable PDFs only (Ollama vision model), transcription, embedding, and tagging
- Workers find work through an API query for unprocessed entries; no job queue (no Celery, Redis, or Mongo queue)
- A worker processes an entry only once it has been untouched for about a minute
- Workers send only results, never an edit of the content, through the API; the API itself adds OCR text and transcripts to the content (see Text from attachments)
- Tags, embeddings, and other results about the entry are conditional on its work stamp; stale results are discarded and the entry is reprocessed
- The work stamp is separate from the version number: it changes on a content edit, when an attachment is added or removed, and on a reprocess. The version alone misses attachment changes. Adding OCR text doesn't change it, so that an entry doesn't requeue itself (built 2026-12-27)
- Each vector stores the name of the model that made it, so a model change means a clean re-embed
- Each entry keeps a running list of the worker steps that ran on it, as its provenance: step, model, time, and content version (decided 2026-12-28). A failed run isn't in the list; it shows in the status. So "ran and found nothing" differs from "never ran", and after a new step or a model change the worker can ask for only the entries that need it
- Transcripts keep timestamps
- A transcript starts a new paragraph when the speaker changes, and at least every 35 seconds. With more than one speaker, each paragraph starts with a label (`S01:`, `S02:`), and the label is stored with each segment too (built 2026-12-30)
- The worker transcribes every audio attachment, except on an entry with type `music` (built 2026-12-30)
- The `pdf` step skips reMarkable pages, because an attachment holds only one text and theirs comes from OCR (built 2026-12-30)
- Voice commands (append, edit, and check off) are interpreted by the assistant, not the worker: the worker transcribes a command-type recording and hands it to the assistant, which turns it into a proposal (a full content edit)

### Text from attachments
- OCR runs only on PDFs from the reMarkable interface (source `remarkable`); photos, other images, and other PDFs get none, and neither do new pages emailed from the reMarkable, which keep source `email`, at least for now (decided 2026-12-25; old ones get source `remarkable`, decided 2026-12-31)
- Migrated reMarkable pages get the full treatment too: OCR text in the content, the markers, and the `ocr` tag (decided 2026-12-25)
- If the entry has no text, the OCR text becomes its content; if it has text, the OCR text is added to the end (decided 2026-12-25)
- An entry gets the tag `ocr` when OCR text is added to it (decided 2026-12-25)
- In the content, OCR text sits between `<ocr>` and `</ocr>` (decided 2026-12-25)
- A transcript sits between `<transcript>` and `</transcript>` in the same way, to show that it was generated (built 2026-12-30). It adds no tag, and leaves the entry's format alone
- The rest of this section is proposed (2026-12-25); the API's part was built 2026-12-27 and the desktop part 2026-12-30, but not the worker's OCR step:
  - The worker sends the text to the attachment, and the API adds it to the content, so a worker's token can't edit or replace content
  - The addition is a normal version, recorded under the worker's name
  - The API adds the tag in the same write as the text, as a manual tag, not an auto-generated one: regenerating tags doesn't drop it, and once removed by hand it doesn't come back
  - Each marker has its own line, with a blank line before and after it, or the markdown inside doesn't render
  - The markers are only for display: they can be edited or deleted like other text, and the attachment records whether its text was added
  - Previews, snippets, search, and embeddings skip the markers; otherwise a reMarkable page would show `<ocr>` as its first line in the sidebar, and a search for "script" would find every transcript
  - The desktop app hides the markers and draws the block with a border and a small label ("OCR" or "generated transcript"); the editor shows the markers
  - The `ocr` tag doesn't count toward smart streams or tag suggestions, so it can't pull unrelated entries together; searching for it still works
  - Each attachment's text is added only once. A retry or a re-run with a better model updates only the text on the attachment, so it never repeats text, overwrites edits, or brings back text that was deleted
  - The worker skips attachments that already have text, except on a reprocess
  - The worker joins the pages of a PDF in order, and handles several attachments in order; it stops at the first failure, so the order holds after a retry
  - A page with no text adds nothing
  - If the entry is being edited at that moment, the save merges as usual. When the edit started from an empty entry, the API puts a blank line between the two texts, because the plain merge joins them with no space
  - Audio transcripts follow the same rules, except for the tag and the format; timestamps stay on the attachment
  - Text that is already inside a PDF (extracted, not OCR) stays on the attachment, so a long document doesn't fill the entry; it is searchable there
  - Text in photos and in scanned PDFs with no text inside is not searchable
  - Once the text is in the content, search and embeddings use only the content, and the desktop app hides the attachment's "text" section

### Tagging
- Hybrid: candidate tags come from similar entries (vector search), and a local LLM picks from them, rarely adding new ones
- Evaluate against existing hand tags (hide them and see what's recovered) before settling on an approach
- Source markers (`_remarkable`, `_notes_app`, and `_email`) move to the `source` field as `remarkable`, `notes`, and `email`; migrated entries with no marker get `desktop` (decided 2026-12-31)
- Old reMarkable pages are entries with the `_remarkable` tag and a stored PDF. The old email connector gave emailed ones both `_remarkable` and `_email`; those get source `remarkable`, so they get OCR (decided 2026-12-31)
- When a page switches to markdown, its typed text is stored unchanged and keeps its line breaks (the app's renderer has `breaks` on), but extra spaces collapse, and characters like `#`, `*`, or a four-space indent can display as formatting
- `date:` and `place:` facets are input shorthand, not tags, and are only needed for typed or spoken input. Not built yet (planned 2026-12-31):
  - Today repa saves `place:name` and `date:...` as ordinary tags, and the entry's location and time don't change. Nothing in the API or the interfaces reads them (checked 2026-12-31)
  - Build it in the API, when it saves an entry's tags. The email, Notes, reMarkable, and desktop interfaces already send the words as tags, so they need no change. The Voice Memos interface sends no tags
  - `place:name` becomes the location of that place, and the tag goes away. It counts as a location set explicitly, so a photo's location doesn't replace it
  - `date:` becomes the entry's time in the same way
  - If no place matches, or the date can't be read, the tag stays, so nothing is lost
  - Names match by the same rules as in the transfer. Email, Notes, and the desktop app split tags at spaces, so a name of two words needs a form like `place:new-york`, and a hyphen must match a space
  - It needs the list of places, which the transfer filled in

### Location
- A GeoJSON point with a 2dsphere index, plus accuracy when the device reports it
- Places become a collection (a name plus a point and radius; polygons are left out until something needs them), resolved at query time — replacing the 4-character geohash prefixes in `places.yaml`
- Migration: the current location field mixes geohashes and raw place names; separate them (the geohash alphabet lacks a, i, l, and o; see The transfer for the rules)
- Location is per entry: the capturing device (phone, watch, or web) attaches its location at capture; no continuous GPS track
- Images keep their EXIF; the worker reads GPS, capture time, and UTC offset (`OffsetTimeOriginal`) from each image and stores them on the attachment
- Upload paths must preserve photo location (the iOS share sheet and some photo pickers strip it)
- An entry's location, in order of precedence: set explicitly (a `PATCH`, which marks the entry with `location_set`), from a photo's EXIF, or from the device at capture (built 2026-12-31)
- The API picks the location when it reads the entry, so the device's location is never overwritten, and it comes back if the photo is removed. With several photos, the first one with a location counts
- A location gives the entry's timezone, through an offline lookup with `tzfpy` (built 2027-01-01). Like the location, the API works it out when it reads the entry. Only the offset changes, never the moment in time
- The client's offset counts only for an entry with no location. A location at sea gets the zone of its longitude
- A photo's EXIF offset doesn't set the entry's timezone: without a location, the client's offset is the better guess, because the photo can be from another day or season

### Editing and sync
- Saving: ⌘S, or switching context (another entry, another stream, or leaving the page); each save is a version; no edit mode and no save button
- Ticking a checkbox saves immediately, as its own version, through a normal content edit (decided 2026-12-25)
- Every entry has a version number, and each edit declares the version it started from
- If that version is still current, the edit is accepted; otherwise, three-way merge with diff-match-patch (the base is rebuilt from version history), and if the merge fails, return a conflict with both versions for the client to resolve
- No CRDTs
- Clients generate ObjectIds, so entries created offline have ids immediately and retried uploads don't duplicate
- A "changes since" endpoint, driven by a change counter that only goes up
- Each write saves the entry and raises the counter in one transaction, so overlapping saves can't make a client skip an entry (proposed 2026-12-25)
- Soft deletes, which also makes deletes undoable
- The Notes replacement is an offline-first client of the same API (local store plus a queue of pending edits); entries arrive immediately, so the two-week wait goes away


### Backups
- `core/backup.py` (built 2026-12-25) writes a dump of the whole database to `data/backup`, one file per day, and keeps the newest 30
- `backup.py test` restores the newest dump into a temporary container and checks each entry's versions and each file's checksum; `backup.py restore FILE` restores into an empty database
- The dump comes first and the files second, so every file that the dump names is already on disk
- Offsite copy: restic to S3, encrypted on the Mac before upload, with 30 daily, 12 weekly, and all monthly snapshots (decided 2026-12-25); it replaces the old system's tarball upload, and it runs when `config.yaml` has a `restic` repository and password
- Schedule: every 4 hours from cron (the line is in `crontab.smp`); setup and restore steps are in `backup/README.md`
- Still open: an alert when a backup fails

The rest of this section is proposed, except where it says decided.

- Old system's setup: every 4 hours, `mongodump` is tarred and uploaded to S3 as `nh_<day-of-month>.tar.gz`, plus Time Machine
- Gaps in the old setup: files (`static/data`) aren't in the S3 copy; the day-of-month key keeps only about a month of history (unless bucket versioning is on); encryption is S3's default, with AWS-held keys; script output is discarded, so failures are silent
- Backup routine (decided 2026-12-16): runs periodically and writes a compressed `mongodump` to `data/backup/`, rotating old dumps, so Time Machine and the S3 backup both pick it up
- Exclude `data/mongo` and `data/mongot` from Time Machine and any cloud sync: live database files copy badly, and the dump is the backup
- Keep Time Machine as the fast local restore; it covers `data/backup` and `data/files`
- Back up `data/backup` and `data/files`; skip `data/mongot`, which is rebuildable
- Alert when the last successful snapshot is more than a day old (e.g. an email to the to-do address)
- Periodically run `restic check` and test-restore into a scratch database
- Key safety: more than one restic key (`restic key add`), one in the password manager and one on paper; do one restore from another machine using only the paper key
- Version history and soft deletes cover mistakes inside the system; backups cover losing the machine


## Interfaces (provisional)

Every interface is a client of the same API, with its own token (see Authentication).

### Web app (laptop)
- In progress as `interfaces/desktop/` (plain JS, no build step), against the stub
- A Notes-style layout: a sidebar plus a main pane
- The sidebar shows either recents or search results, each with a preview
- Pinned entries stay at the top in recents mode
- The main pane shows the current entry: markdown editor, PDF and image viewer, and audio player
- The main pane can expand to show edit history
- Saving with ⌘S or by switching context; details under Editing and sync
- Served by its own server (`interfaces/desktop/server.py`), which can run on a different machine from the API (the API itself stays pure JSON); the server is local, so the app is effectively always online
- The editor needs a conflict view for when a save comes back as a conflict
- Why plain JavaScript: a framework (React, Svelte, and the like) needs a build step and more machinery than one user needs. With htmx and server-rendered pages, the app would no longer talk to the JSON API directly, so it wouldn't test the API
- Not built: a diff view in the history, search by attachment type (image, PDF, or audio), and possibly a code-style editor

### iOS app
- The same layout and features as the web app
- Native: Siri's App Intents require it, and iOS web apps have no background sync and their cached data can be evicted
- Offline-first: caches pinned and recent entries plus a queue of pending edits; older entries and attachments load on demand
- Search needs the server (embeddings and `mongot`); offline search is limited to plain-text search of cached entries
- Replaces Notes.app, which is retired once the app exists

### Watch app
- Capture only: start recording quickly, and after stopping, choose what the recording is
- Use cases: music ideas, conversations, self-talk, Teo snippets, and to-dos for the email to-do address
- The choice sets the entry type, which drives the workers: music (no transcription), conversation (long audio, possibly speaker separation), self-talk and Teo (transcribe and tag), and to-do (transcribe and email); with no choice, a spoken tag or a worker guess sets it, as for Voice Memos
- Recordings carry location and are queued on the watch until the server is reachable
- Likely a small custom watch app (record, stop, pick a type, upload in the background); undecided vs built-in Voice Memos or Shortcuts
- No watch yet (possibly an Ultra); the Digital Crown can't be reassigned, so quick launch is a complication or the Ultra's Action button
- Massachusetts requires all-party consent to record conversations, which matters for meetings
- Voice commands recorded on the watch are processed later, with no confirmation screen; options: apply automatically (version history makes undo easy), queue the proposal for confirmation on the phone or web, or confirm via notification

### Voice Memos (interim, until a watch exists)
- Recorded on iOS, read on the Mac from the iCloud-synced recordings (`~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/`, `.m4a` files plus `CloudRecordings.db`); the path and the database schema are unverified
- Kinds of recording: music doodles, self-talk, Teo snippets, and conversations with several people
- Filing memos into Voice Memos folders is rejected: too much friction for spontaneous recordings
- An optional spoken tag at the start or end ("tag: Teo"); there isn't always a chance to say one, for example when recording Teo
- The interface uploads only the original audio
- A separate local worker (the first "smart" client) transcribes it (built 2026-12-30; the rest of this line is not) and applies a spoken tag if it finds one; otherwise it guesses (music or speech, how many speakers, maybe Teo by voice, which drifts as a child's voice changes) and marks the guess unconfirmed
- Guesses are confirmed in an inbox in the desktop app
- The worker comes after the core, which first needs audio attachments, transcript and tag fields, an unconfirmed state, and a query for unprocessed entries
- iOS 18+ embeds its own transcript in the `.m4a` (a `tsrp` atom, JSON); a bonus, but transcription still runs locally
- Needs Full Disk Access; the format is undocumented and may break with OS updates; close Voice Memos while reading the database
- Alternative: a share-sheet Shortcut that uploads directly (needs the server reachable, with no offline queue)

### reMarkable
- Ingestion only: `interfaces/remarkable/` (SSH over USB, pulls the "Quick sheets" notebook as PDF, one entry per page); tested against the stub
- New pages get New York's UTC offset, because a page has no location to take a timezone from (decided and built 2027-01-01)
- Pages go through handwriting OCR

### Email
- Ingestion only: `interfaces/email/` (Fastmail over IMAP, unread mail plus attachments, sender must pass SPF, DKIM, and DMARC); tested against the stub
- Outgoing: a worker emails to-dos to the to-do address

### Notes.app (interim, until the iOS app)
- Ingestion only: `interfaces/notes/` posts notes from the "Notes" folder once they are 14 days old, then deletes them (to Recently Deleted)
- Skips "New Note" and notes whose titles start with "PIN"; keeps a note whose attachments it can't upload
- Listing checked on the Mac with `--dry-run`; real posting and deleting not run yet

### Assistant (chat)
- An AI assistant over the journal for queries simple and complex: "what's unchecked on my grocery list?" or "summarize all my entries about that new project and email Sue"
- An interface, not part of the core API: a client with its own token (`read` plus `capture`), whose tools wrap core API calls
- Agentic RAG: a local LLM (via Ollama tool calling) with tools for search (keyword, meaning, time, place, and tag), get an entry, read a checklist, prepare an edit, and draft an email
- Runs on the server (same codebase, possibly the same process, but only through the core API) and exposes its own endpoints: sessions with streamed replies for chat panels, a one-shot `ask` for voice, and pending proposals
- Owns sessions, proposals, and voice-command interpretation (for live requests and for recordings the worker hands over); the core API never depends on it, so if Ollama is down only the assistant fails
- The web and iOS apps get a chat panel on its endpoints; an MCP server over the core API is an optional extra (LM Studio, for one, can use it as a ready-made local chat window)
- Checklists are parsed from the markdown directly (no LLM needed for that); the LLM works out intent and phrases replies
- Proposals: anything that edits or sends is prepared as the exact core-API request (e.g. the content of Groceries with item 3 ticked, based on version 12), stored by the assistant with an expiry
- The confirming client (iOS app, web app, or Siri via the iOS app) sends that request itself with its own `write` token; a stale proposal fails as a `409` conflict
- The approval shows exactly what will change or leave the system; sends are proposals too (a handoff to Apple Mail, or an email request)
- Conversations need context ("that new project"), so chat sessions keep history, possibly stored
- Many matching entries are summarized in batches, then combined
- Model size is the limit: models under about 27B are unreliable at chaining tool calls, and 27B–32B models need roughly 16–20 GB, so a 32 GB+ Mac; 8B is fine for single-step questions
- Needs the server reachable and a synchronous reply, unlike the queued capture path
- Emailing other people: on the Siri path, Apple's Mail and Contacts handle it; from web chat, the server would need SMTP sending as you plus an address book; undecided whether web chat needs this, or sending stays on iPhone and Siri

### Siri
- The middle path: Siri is the voice front end, and the journal is not put in Siri's semantic index
- The native iOS app exposes App Intents that pass the spoken request to the assistant's `ask` endpoint; the server searches and reasons with the local model and returns a short answer
- For actions, Siri asks for confirmation and the iOS app applies the proposal with its own `write` token
- Siri sees the question and the answer, not the journal; accepted, since Apple already holds photos, calendar, texts, and more
- Actions hand off to Apple's apps where possible (Mail and Contacts for "email Sue"), which may make an address book and SMTP for others unnecessary
- Also gives voice on the watch, and onscreen context ("check off this one")
- Heavier Siri requests may run on Apple's Private Cloud Compute or a Gemini-based tier, and routing isn't controllable
- Siri won't wait long (exact limit unknown), and summarizing many entries locally can take a minute; fallback: "I'll put it in your journal" or "I'll email you"

### Open questions
- Web app: keep the monospace, minimal look?
- Web app: keep the old system's tag cloud, and where? (It could become a stream picker)
- Web app: how are places shown: just the name, or a small map? (Now it is a `⌖` that links to a map, with the name as hover text)
- Web app: where does the assistant's chat panel go?
- What `source` do watch recordings and entries saved by the assistant get? (Decide when they are built.)
- How are voice commands recorded on the watch confirmed (see Watch app)?
- Does web chat send email to other people, or does that stay on iPhone and Siri?
- Does a to-do memo also stay as an entry, or is it only emailed?
- Conversations with several people: transcribe them, store only the audio, or skip them?

## Core API build order (proposed 2026-12-25)

The core replaces the stub and keeps its routes, so the desktop app and the interfaces need few changes.

1. Containers, `db.py`, config, and the token script (done 2026-12-25)
2. Entries: create, edit, merge, history, trash, and `/changes` (done 2026-12-25)
3. Attachments, with thumbnails, and range support for audio (done 2026-12-25)
4. Backup routine, with a tested restore (done 2026-12-26; moved up 2026-12-25, because the Notes interface deletes each note after posting it)
5. Recents, pins, tags, places, streams, and keyword search; the desktop app can switch from the stub now (done 2026-12-27)
6. Worker endpoints: find unprocessed entries, and write transcripts, tags, and vectors (done 2026-12-27; the worker is separate, see Processing pipeline)
7. Migration of the old entries (done 2027-01-01; see The transfer)
8. Search by meaning, which needs vectors from a worker first

## First steps

- Clarify the scope and goals (done — see Decisions)
- Evaluate the current setup, decide what to keep in terms of approach and technologies (done — see Decisions)
- Sketch out an architecture (in progress — endpoints in `API.md`)


## Code conventions (for the future)

- Everything conforms to PEP 8
- No commenting
- Code should be self-explanatory
- Lean on Pythonic syntactic sugar like comprehensions, but otherwise no funny stuff that is too dense for a human to read well and make sense of
- DRY
- Succinct! Direct! How short and elegant can we make this code be?
- Minimal, but battle-tested, imports

- This is a single-user platform. Let's not over-engineering anything.

