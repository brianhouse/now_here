# repa API (draft)

A first pass at scoping the core API endpoints. The decisions behind them are in `CLAUDE.md`. The assistant (sessions, proposals, and voice commands) is an interface with its own endpoints, described there.

## Conventions
- All paths are under `/api`
- JSON in and out, except file uploads (multipart) and file downloads
- Ids are Mongo ObjectIds as hex strings; clients may generate them
- Times are ISO 8601 in UTC, with the UTC offset alongside
- An entry with a location gets the `offset` of that location's timezone, on the entry's date. The `offset` that the client sent counts only for an entry with no location
- Every request carries `Authorization: Bearer <token>`
- Scopes: `read` (read-only), `capture` (create entries and attachments, nothing else), `process` (find unprocessed entries and write worker results, nothing else), and `write` (everything, including the other three); a token can hold more than one
- Each endpoint below names the scope it needs
- Lists use cursor pagination: `cursor` and `limit` in, `items` and `next_cursor` out
- Errors: `{"error": "<code>", "detail": "<message>"}` with a matching HTTP status
- A content edit based on an old version is merged and returns `200` with `merged: true`; if the merge fails, it returns `409` with both versions

## Entries
- `GET /entries` (read): recent entries as summaries, without the pinned ones (see Pins); params `cursor` and `limit`
- `GET /entries/search` (read): search, returning summaries, newest first, plus `mode_used`; params `q`, `cursor`, and `limit`
  - in `q`, a word that is a tag finds entries with that tag (several tags: any of them), `+tag` requires a tag, `-tag` excludes it, and other words and `"quoted phrases"` must all be in the text, the tags, or the text inside an attached PDF
  - `source:remarkable` in `q` keeps only entries with that source (several: any of them)
  - the rest of this list comes with search by meaning (step 8), along with snippets and scores
  - `mode` is optional: `hybrid` by default, or `keyword` or `semantic` as an override (for the assistant and debugging)
  - if embeddings are unavailable (Ollama down), falls back to keyword and says so in the response
  - filters: `from`, `to`, `place` or `near` (lat, lon, and radius), `tags`, `type`, `source`, and `has_attachments`
- `GET /entries/{id}` (read): the full entry: content, metadata, attachments, links, backlinks, version number, and processing status; no version history
  - `status` has a `state`: `queued`, `running`, `done`, or `failed`; on failure it names the step and the error, e.g. `{"state": "failed", "step": "transcribe", "error": "..."}`
  - `steps` lists every finished run of a worker step, oldest first, e.g. `{"step": "tag", "model": "...", "time": "...", "version": 3}`; `version` is the version of the content at that moment. Runs are only ever added, and a step that isn't in the list never ran
  - `type_confirmed` is true if a person or a spoken tag set the type, false for a worker's guess, and null if nothing set it
- `GET /entries/{id}/similar` (read): entries closest by meaning
- `POST /entries` (capture): create; JSON only, and files go in a second call (see Attachments)
  - body: `id` (optional, client-generated), `content`, `tags`, `type`, `time`, `offset`, `location`, `source`, and `source_id`
  - `source` names the interface: `desktop`, `mobile`, `vms`, `email`, `notes`, or `remarkable`
  - idempotent on `id` and, when there is a `source_id`, on `source` plus `source_id`, so retries and connector re-runs never duplicate
  - returns `201` for a new entry, and `200` with the existing entry if it was already there
  - returns the full entry, but a token with only `capture` gets just `id` and `attachments`
- `PUT /entries/{id}/content` (write): replace content; body `content` and `base_version`; returns `200` or `409`
- `PATCH /entries/{id}` (write): metadata only (`pinned`, `tags`, `location`, `time`, and `type`); last write wins, no version entry
  - a `location` set here always counts. Otherwise the entry has the location of its first photo that has one, or else the `location` from `POST /entries`
- `DELETE /entries/{id}` (write): soft delete
- `POST /entries/{id}/restore` (write): undo a soft delete
- `GET /trash` (read): soft-deleted entries
- `GET /entries/{id}/history` (read): versions, newest first, paginated; the only route that returns history; each version has `version`, `time`, `author` (the name of the token that made it), and `content`
- `POST /entries/{id}/reprocess` (write): queue the entry again; a failed entry keeps the attachment texts that it already has, and any other entry gets them all made again

## Attachments
- `POST /entries/{id}/attachments` (capture): upload one or more files (multipart, each in a field named `files`); saves all of them or none
  - returns the full entry, but a token with only `capture` gets just `id` and `attachments`
- Each attachment has `id`, `kind` (`image`, `audio`, `video`, `pdf`, or `file`), `filename`, `content_type`, `size`, and `thumbnail` (true or false); summaries have `thumbnail`, the id of the first attachment that has one
  - in a full entry, each one also has `transcript` (its text, if that text isn't in the entry's content) and `metadata` (`location`, `time`, and `offset` from a photo's EXIF)
- `GET /attachments/{id}` (read): the original file, with HTTP range support
- `GET /attachments/{id}/thumbnail` (read): a WebP of up to 600 pixels (images and PDF first pages)
- `GET /attachments/{id}/text` (read): its text, with `kind`, `text`, `model`, `segments`, and `in_content`; `404` if it has none
- `DELETE /entries/{id}/attachments/{attachment_id}` (write): remove an attachment from the entry; its file stays on disk

## Streams
- `GET /stream` (read): full entries in time order, each with `matched` (the tags that pulled it in), plus `total` and `stream_tags`
  - what to show: `like` (an entry id, for its smart stream), `tags` (comma-separated; with `like`, the tags still switched on), or `q` (a search); with none of these, every entry
  - filters within the stream: `start`, `end`, `place`, `source`, and `text`
  - membership rules are in `CLAUDE.md`, under "Streams"

## Pins
- `GET /pinned` (read): pinned entries and pinned searches in order, each with its pin id
- `POST /pinned-searches` (write): pin a search; body `q`
- `PUT /pins/order` (write): reorder; body `ids` (pin ids)
- `DELETE /pins/{id}` (write): unpin an entry or a search
- An entry is pinned with `PATCH /entries/{id}`

## Workers
- A worker's token holds `read` plus `process`
- `GET /unprocessed` (process): entries that need work and that nobody has changed for a minute, oldest first; params `limit`, `step`, and `model`
  - each item has `id`, `stamp`, `source`, `type`, `status`, `steps`, and `attachments`, which tell the worker what steps to run (OCR only for PDFs with source `remarkable`); the content comes from `GET /entries/{id}`
  - each attachment has `text_done`: false if it has no text yet, or if a reprocess asks for new text
  - it also has `metadata_done`: false until `attachments` (below) was sent for it
  - there is no cursor, because an entry leaves the list once it is `done` or `failed`; ask again until the list is empty
  - `running` entries are in the list too, so that an entry isn't lost when the worker stops halfway; this assumes one worker at a time
  - with `step`, it lists finished entries that have no run of that step; add `model` to include the ones whose newest run of it used a different model. Run only that step on them, ignore `text_done` and `metadata_done`, and send the run; that takes the entry off the list
- `PUT /attachments/{id}/text` (process): save an attachment's text; body `kind` (`ocr`, `transcript`, or `extracted`), `text`, `model`, and `segments` (for audio: a list of `start`, `end`, `speaker`, and `text`; times are in seconds, and `speaker` is a label such as `S01`, or null)
  - `extracted` text (already inside a PDF) stays on the attachment only
  - for `ocr` and `transcript`, the first time, the API also adds the text to the end of the entry's content, or makes it the content if the entry is empty; this creates a version; the text goes in between `<ocr>` and `</ocr>` lines, or `<transcript>` and `</transcript>` lines; OCR text also adds the `ocr` tag and sets the entry's format to markdown
  - later calls replace only the text on the attachment, never the content; empty text adds nothing
  - needs no stamp, because the result depends only on the file
- `PATCH /entries/{id}/derived` (process): write the other results; never touches content
  - body: `stamp`, plus any of:
    - `status`: `state` (`running`, `done`, or `failed`) and `step`; `failed` needs `step` and `error`
    - `steps`: the steps that ran, in order, e.g. `[{"step": "ocr", "model": null}, {"step": "tag", "model": "model-name"}]`; the API adds them to the end of the entry's list, with the time and the version. Send a step once it has finished for the whole entry, even if it found nothing; `model` is null if there was nothing for it to do (OCR on an entry with no PDF)
    - `tags`: replaces the auto tags, and leaves manual tags alone
    - `type`: a guess, stored with `type_confirmed: false`; add `type_confirmed: true` for a spoken tag; ignored if the entry's type is already confirmed
    - `attachments`: by attachment id, the `location`, `time`, and `offset` from a photo's EXIF; stored on the attachment. Send it for a photo without EXIF too, as an empty object
    - `embedding`: `model` and `vector`
  - returns `409` (`stale`) if the stamp is old; nothing is saved, and the entry stays queued
- Both writes return the same fields as an item in `GET /unprocessed`
- A guessed type is confirmed or corrected with `PATCH /entries/{id}`

## Sync
- `GET /changes` (read): everything changed since `since` (a change counter): new and edited entries, metadata changes, worker results, processing status changes, and soft deletes; returns the changes plus the new counter

## Tags
- `GET /tags` (read): all tags with counts, marked manual or auto
- `POST /tags/rename` (write): rename a tag, merging if the new name already exists; body `old` and `new`; also changes entries in the trash

## Places
- `GET /places` (read)
- `POST /places` (write): body `name`, `lat`, `lon`, and `radius` in meters (default 2000); an entry gets the name of the nearest place that contains it
- `PATCH /places/{id}` (write)
- `DELETE /places/{id}` (write)

## Auth
- Tokens are created and revoked with a CLI script, not through the API

## System
- `GET /status` (read): health: worker queue size, failed jobs, loaded models, and last backup
