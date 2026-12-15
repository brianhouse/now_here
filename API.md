# now/here API (draft)

A first pass at scoping the core API endpoints. The decisions behind them are in `CLAUDE.md`. The assistant (sessions, proposals, and voice commands) is an interface with its own endpoints, described there.

## Conventions
- JSON in and out, except file uploads (multipart) and file downloads
- Ids are Mongo ObjectIds as hex strings; clients may generate them
- Times are ISO 8601 in UTC, with the original UTC offset alongside
- Every request carries `Authorization: Bearer <token>` (or the web app's session cookie)
- Scopes: `read` (read-only), `capture` (create entries and attachments, nothing else), and `write` (everything, including read and capture); a token can hold more than one
- Each endpoint below names the scope it needs
- Lists use cursor pagination: `cursor` and `limit` in, `items` and `next_cursor` out
- Errors: `{"error": "<code>", "detail": "<message>"}` with a matching HTTP status
- A content edit that loses a race returns `409` with the merge result, or both versions if the merge failed

## Entries
- `GET /entries` (read): recent entries as summaries, pinned first; params `cursor`, `limit`, and `pinned_first`
- `GET /entries/search` (read): search, returning summaries with snippets and scores
  - `q`; quoted phrases in it match exactly
  - `mode` is optional: `hybrid` by default, or `keyword` or `semantic` as an override (for the assistant and debugging)
  - if embeddings are unavailable (Ollama down), falls back to keyword and says so in the response
  - filters: `from`, `to`, `place` or `near` (lat, lon, and radius), `tags`, `type`, `source`, and `has_attachments`
- `GET /entries/{id}` (read): the full entry: content, metadata, attachments, links, backlinks, version, and processing status
  - processing status is one of `queued`, `running`, `done`, or `failed`; on failure it names the step and the error, e.g. `{"status": "failed", "step": "transcribe", "error": "..."}`
- `GET /entries/{id}/similar` (read): entries closest by meaning
- `POST /entries` (capture): create; JSON, or multipart to include attachments in the same call
  - body: `id` (optional, client-generated), `content`, `tags`, `type`, `time`, `offset`, `location`, `source`, and `source_id`
  - idempotent on `id` and on `source` plus `source_id`, so retries and connector re-runs never duplicate
- `PUT /entries/{id}/content` (write): replace content; body `content` and `base_version`; returns `200` or `409`
- `PATCH /entries/{id}` (write): metadata only (`pinned`, `tags`, `location`, `time`, and `type`); last write wins, no version entry
- `POST /entries/{id}/append` (write): append text; creates a version
- `POST /entries/{id}/checklist` (write): set checklist item N checked or unchecked; creates a version
- `DELETE /entries/{id}` (write): soft delete
- `POST /entries/{id}/restore` (write): undo a soft delete
- `GET /trash` (read): soft-deleted entries
- `GET /entries/{id}/history` (read): versions, newest first, paginated
- `POST /entries/{id}/reprocess` (write): re-run processing; a failed entry resumes from the step that failed

## Attachments
- `POST /entries/{id}/attachments` (capture): upload one or more files (multipart)
- `GET /attachments/{id}` (read): the original file, with HTTP range support
- `GET /attachments/{id}/thumbnail` (read): the thumbnail (images and PDF first pages)
- `DELETE /entries/{id}/attachments/{attachment_id}` (write): remove an attachment

## Sync
- `GET /changes` (read): everything changed since `since` (a change counter): new and edited entries, metadata changes, worker results, processing status changes, and soft deletes; returns the changes plus the new counter

## Tags
- `GET /tags` (read): all tags with counts, marked manual or auto
- `POST /tags/rename` (write): rename a tag, merging if the new name already exists

## Places
- `GET /places` (read)
- `POST /places` (write): name plus a point and radius, or a polygon
- `PATCH /places/{id}` (write)
- `DELETE /places/{id}` (write)

## Auth
- `POST /auth/session`: exchange a token for the web app's session cookie
- `DELETE /auth/session`: log out
- Tokens are created and revoked with a CLI script, not through the API

## System
- `GET /status` (read): health: worker queue size, failed jobs, loaded models, and last backup

## Open questions
- Does `POST /entries/{id}/checklist` address items by index, by text, or both? (Index is simplest; text survives edits.)
- Does the full entry include version history inline, or only via `/history`? (Proposed: only via `/history`.)
