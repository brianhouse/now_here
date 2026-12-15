# now/here

## Overview

This is a note-taking / second-brain system that House has used since 2005, upgrading and modifying along the way. The most recent revision ported to python and mongo around 10 years ago. It's currently run as a localhost server, with "connectors" to various platforms.


## Goal

We are going to create a next-generation version.
- shed the interface layer so that it is a pure json api that retrieves entries
- we will work on "connectors" on another pass, and the primary front end will become a an app
- we are going to upgrade the mongo version so that we can use vector search / embeddings / free-text queries (also with improved ability to search by time and location)
- in addition to text, the image and PDF end points will be improved (with OCR for PDFs), and an audio end point added geared toward Voice Memos on iOS and WatchOS.
- text (and OCR'd) entries should use markdown (or an enhanced markdown that includes the ability to have checkboxes)


## Decisions (2026-11-07)

### Project
- Developed on the `somewhere` branch; the old system stays in use until the new one is ready, so no live compatibility is needed
- Deployment target is undecided (main laptop, dedicated machine, or AWS), so treat it as config
- Everything should run locally where possible, including AI (embeddings, auto-tagging, OCR, transcription) — no third-party AI APIs
- Network access (e.g. Tailscale) is out of scope for now; the API comes first

### Data and migration
- All existing entries migrate as-is, with no content conversion
- Migration must preserve entry ids so existing internal links resolve
- Markdown is a display concern for new entries, not a backend transformation; each entry has a format flag, so migrated entries keep rendering as preformatted plain text
- Timestamps are currently naive local time stored as if UTC; the new system needs real timezone handling (at least a UTC offset per entry) so entry times line up with photo and voice-memo times, and migrated entries assume a default timezone

### Entries
- Version history is essential: keep the reverse-patch history (currently content only)
- Existing tags stay as-is; future tags are auto-generated, and can be created or edited by hand
- Auto-generated tags are distinguishable from manual ones, so they can be regenerated without clobbering manual edits

### Internal links
- Entries link to other entries by writing `nh/<entry_id>` in the content — always entry ids, never searches
- Keep the syntax so old entries work unchanged
- Upgrade: parse links on save, store them on the entry, and return backlinks
- Match `nh/<id>` precisely rather than any `nh/` substring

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
- Search results include snippets: highlighted matches from full-text search; vector-only matches fall back to the opening lines
- Pinning is a field (a pinned timestamp, for ordering); pinned entries come first in recents
- Metadata changes (pin, tags, and location) are separate from content edits: no version check, last write wins, and no history entry
- Thumbnails (images and PDF first pages) are derivatives made by the worker
- Attachments are served with HTTP range support so audio can seek and stream (Starlette's `FileResponse` does this)
- Edit history is paginated, newest first
- Clients learn about worker results (tags, transcripts, and OCR) and edits from other devices by polling "changes since"
- Entries have a type (text, piano, meeting, entry, or to-do), which routes them through the worker
- Each entry stores its source id (Voice Memo id, email Message-ID, or reMarkable page id) as an opaque string, in its source's own format; a unique index on source plus source id means re-running a connector or retrying an upload never duplicates, and ids from different sources can't clash
- Clients supply capture time with its UTC offset; the API uses that, not ingest time
- The worker can send email (SMTP settings in config), for to-dos
- Long audio (meetings) is transcribed in chunks
- Search filters by time range, place, tags, type, source, and whether an entry has attachments, plus "entries similar to this one"
- Search defaults to hybrid (keyword plus meaning); quoted phrases match exactly; mode is an optional override; if embeddings are unavailable, it falls back to keyword and says so
- Attachments can be added to and removed from an existing entry, and fetched with their thumbnails; the request size limit allows hour-long audio (about 60 MB)
- Server-side content operations (append text, and toggle checklist item N) for clients that can't send the whole entry; each creates a version and is conflict-checked
- Checklists use GitHub-flavored task lists (`- [ ]` and `- [x]`), so the server can parse them reliably
- Trash: list soft-deleted entries and restore one
- Tags: list with counts (for autocomplete and a tag cloud), and rename or merge
- Places: create, edit, and delete
- Each entry has one processing status: queued, running, done, or failed; a failure names the step and the error; a failed entry can be reprocessed from that step (or fully, e.g. after a model change); the worker has retry limits
- "Changes since" includes soft deletes, metadata changes, worker results, and processing status changes
- Times are returned in UTC plus the original UTC offset
- Lists include place names (a lookup per entry, or a cached place id refreshed when places change)

### Authentication (proposed)
- Nothing is exposed beyond localhost yet, but token auth is built in from the start, so nothing changes when it goes on the network
- One token per interface (web app, iPhone, watch, each connector, and each Shortcut), stored hashed, sent as `Authorization: Bearer`, and individually revocable
- The token names the interface, which also records which device made each edit
- Three scopes: `read` (read-only), `capture` (create entries and attachments, nothing else), and `write` (everything); a token can hold more than one
- `capture` for the watch and connectors, so a leaked token can add junk but can't edit or delete; `write` for the web and iOS apps; `read` plus `capture` for the assistant (it can save an answer as a new entry, but never edits)
- If watch voice commands ever apply automatically, the assistant gets a narrow extra permission for append and checklist only
- Email ingestion checks that the sender passed SPF, DKIM, and DMARC (Fastmail's `Authentication-Results` header), not just the From address, which is easy to forge
- The web app takes a token once and holds it in an HttpOnly session cookie, via a login endpoint that exchanges the token for the cookie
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
- Candidates: Parakeet TDT v3 via `sherpa-onnx` (more accurate in English, faster, fewer hallucinations in silence, 25 languages, hotwords untested) or Whisper (99 languages, initial prompt for names and jargon); choose by testing on real memos
- Four processes: API, worker, Ollama, and Mongo (with `mongot`)
- To verify: `mongot` may be Linux-only (Docker on a Mac via `mongodb-atlas-local`) and may need a replica set (a single node is fine)

### Files
- Text and metadata live in Mongo; originals (images, PDFs, and audio) live on disk
- Originals are stored untouched (HEIC, m4a, and PDF as uploaded — the current PNG conversion drops EXIF), with derivatives generated alongside
- Derived text (OCR and transcripts) and embeddings are stored on the entry so they're searchable; the files remain the source and can be reprocessed
- An entry can have multiple attachments, each with its own id, type, and filename
- One configurable storage root outside the repo (not `static/data`), so S3 is a later swap
- Files are served through the API, not as static files
- Backups must cover files as well as the database (see Backups)

### Processing pipeline
- The API saves the entry immediately and marks it queued; a separate worker does the slow work
- Worker steps: PDF text extraction (PyMuPDF), OCR for scans and handwriting (Ollama vision model), transcription, embedding, and tagging
- Mongo is the job queue — no Celery or Redis
- The worker processes an entry only once it has been untouched for about a minute
- The worker writes only derived fields, never content, and its writes are conditional on the entry version it read; stale results are discarded and the entry is reprocessed
- Each vector stores the name of the model that made it, so a model change means a clean re-embed
- Transcripts keep timestamps
- Voice commands (append, edit, and check off) are interpreted by the assistant, not the worker: the worker transcribes a command-type recording and hands it to the assistant, which turns it into a proposal

### Tagging
- Hybrid: candidate tags come from similar entries (vector search), and a local LLM picks from them, rarely adding new ones
- Evaluate against existing hand tags (hide them and see what's recovered) before settling on an approach
- Source markers (`_remarkable`, `_notes_app`, and `_email`) move to a `source` field
- `date:` and `place:` facets are input shorthand, not tags, and are only needed for typed or spoken input

### Location
- A GeoJSON point with a 2dsphere index, plus accuracy when the device reports it
- Places become a collection (a name plus a point and radius, or a polygon), resolved at query time — replacing the 4-character geohash prefixes in `places.yaml`
- Migration: the current location field mixes geohashes and raw place names; separate them (the geohash alphabet lacks a, i, l, and o)
- Location is per entry: the capturing device (phone, watch, or web) attaches its location at capture; no continuous GPS track
- Images keep their EXIF; the worker reads GPS, capture time, and UTC offset (`OffsetTimeOriginal`) from each image and stores them on the attachment
- Upload paths must preserve photo location (the iOS share sheet and some photo pickers strip it)
- An entry's location, in order of precedence: set explicitly, from a photo's EXIF, or from the device at capture
- A location gives the entry's timezone (via a location-to-timezone lookup), as does a photo's EXIF offset

### Editing and sync
- Saving: ⌘S, or switching context (another entry, another stream, or leaving the page); each save is a version; no edit mode and no save button (see `DESKTOP.md`)
- Ticking a checkbox saves immediately, as its own version
- Every entry has a version number, and each edit declares the version it started from
- If that version is still current, the edit is accepted; otherwise, three-way merge with diff-match-patch (the base is rebuilt from version history), and if the merge fails, return a conflict with both versions for the client to resolve
- No CRDTs
- Clients generate ObjectIds, so entries created offline have ids immediately and retried uploads don't duplicate
- A "changes since" endpoint, driven by a change counter that only goes up
- Soft deletes, which also makes deletes undoable
- The Notes replacement is an offline-first client of the same API (local store plus a queue of pending edits); entries arrive immediately, so the two-week wait goes away


### Backups (proposed, undecided)
- Current setup: every 4 hours, `mongodump` is tarred and uploaded to S3 as `nh_<day-of-month>.tar.gz`, plus Time Machine
- Gaps in the current setup: files (`static/data`) aren't in the S3 copy; the day-of-month key keeps only about a month of history (unless bucket versioning is on); encryption is S3's default, with AWS-held keys; script output is discarded, so failures are silent
- Keep Time Machine as the fast local restore; it covers everything, including files
- Replace the tarball upload with restic to S3: encrypted on the laptop before upload, incremental with no duplicate data, and snapshots with a retention policy (e.g. 30 daily, 12 weekly, and all monthly)
- Back up a fresh `mongodump` and the file storage root; skip the `mongot` indexes, which are rebuildable
- Alert when the last successful snapshot is more than a day old (e.g. an email to the to-do address)
- Periodically run `restic check` and test-restore into a scratch database
- Key safety: more than one restic key (`restic key add`), one in the password manager and one on paper; do one restore from another machine using only the paper key
- Alternative to encrypted cloud backup: an unencrypted offsite copy on a drive at the studio, synced with `rsync` on visits (no key to lose, but only as current as the last visit)
- Version history and soft deletes cover mistakes inside the system; backups cover losing the machine


## Interfaces (provisional)

Every interface is a client of the same API, with its own token (see Authentication).

### Web app (laptop)
- A Notes-style layout: a sidebar plus a main pane
- The sidebar shows either recents or search results, each with a preview
- Pinned entries stay at the top in recents mode
- The main pane shows the current entry: markdown editor, PDF and image viewer, and audio player
- The main pane can expand to show edit history
- Saving with ⌘S or by switching context; details in `DESKTOP.md`
- Served locally alongside the API (the API itself stays pure JSON); the server is local, so the app is effectively always online
- The editor needs a conflict view for when a save comes back as a conflict

### iOS app
- The same layout and features as the web app
- Native: Siri's App Intents require it, and iOS web apps have no background sync and their cached data can be evicted
- Offline-first: caches pinned and recent entries plus a queue of pending edits; older entries and attachments load on demand
- Search needs the server (embeddings and `mongot`); offline search is limited to plain-text search of cached entries
- Replaces Notes.app, which is retired once the app exists

### Watch app
- Capture only: start recording quickly, and after stopping, choose what the recording is
- Use cases: piano ideas, meetings, direct entries and thoughts, and to-dos for the email to-do address
- The choice sets the entry type, which drives the worker: piano (no transcription), meeting (long audio, possibly speaker separation), entry (transcribe and tag), and to-do (transcribe and email)
- Recordings carry location and are queued on the watch until the server is reachable
- Likely a small custom watch app (record, stop, pick a type, upload in the background); undecided vs built-in Voice Memos or Shortcuts
- No watch yet (possibly an Ultra); the Digital Crown can't be reassigned, so quick launch is a complication or the Ultra's Action button
- Massachusetts requires all-party consent to record conversations, which matters for meetings
- Voice commands recorded on the watch are processed later, with no confirmation screen; options: apply automatically (version history makes undo easy), queue the proposal for confirmation on the phone or web, or confirm via notification

### Voice Memos (interim, until a watch exists)
- Reads recordings synced to the Mac (`~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/`, `.m4a` files plus `CloudRecordings.db`)
- The Voice Memos folder sets the entry type (Piano, Meeting, Entry, or To-do), and moving a memo into a folder is the "done" signal; folder storage in the database is unverified, with a title prefix as the fallback
- iOS 18+ embeds its own transcript in the `.m4a` (a `tsrp` atom, JSON); a bonus, but transcription still runs locally
- Needs Full Disk Access; the format is undocumented and may break with OS updates; close Voice Memos while reading the database
- Alternative: a share-sheet Shortcut that uploads directly (needs the server reachable, with no offline queue)

### reMarkable
- Ingestion only: the existing connector (SSH over USB, pulls the "Quick sheets" notebook as PDF), ported to the new API
- Pages go through handwriting OCR

### Email
- Ingestion only: the existing Fastmail connector (IMAP, unread mail plus attachments), ported to the new API
- Outgoing: the worker emails to-dos to the to-do address

### Assistant (chat)
- An AI assistant over the journal for queries simple and complex: "what's unchecked on my grocery list?" or "summarize all my entries about that new project and email Sue"
- An interface, not part of the core API: a client with its own token (`read` plus `capture`), whose tools wrap core API calls
- Agentic RAG: a local LLM (via Ollama tool calling) with tools for search (keyword, meaning, time, place, and tag), get an entry, read a checklist, prepare an edit, and draft an email
- Runs on the server (same codebase, possibly the same process, but only through the core API) and exposes its own endpoints: sessions with streamed replies for chat panels, a one-shot `ask` for voice, and pending proposals
- Owns sessions, proposals, and voice-command interpretation (for live requests and for recordings the worker hands over); the core API never depends on it, so if Ollama is down only the assistant fails
- The web and iOS apps get a chat panel on its endpoints; an MCP server over the core API is an optional extra (LM Studio, for one, can use it as a ready-made local chat window)
- Checklists are parsed from the markdown directly (no LLM needed for that); the LLM works out intent and phrases replies
- Proposals: anything that edits or sends is prepared as the exact core-API request (e.g. tick checklist item 3 in Groceries, based on version 12), stored by the assistant with an expiry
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
- How are voice commands recorded on the watch confirmed (see Watch app)?
- Does web chat send email to other people, or does that stay on iPhone and Siri?
- "entry" is both the record and one of its types; rename the type (e.g. "thought" or "note")?
- Does a to-do memo also stay as an entry, or is it only emailed?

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

