# now/here desktop app (design draft)

A working document for the browser-based desktop app, designed before the API is built. Anything it shows the API needs goes under "API implications" at the bottom, then into `API.md`.

## Approach
- Design and build the app first, against a stub API that returns fake fixture entries; switch to the real API once it exists
- The app is a pure client of the JSON API (no server-rendered pages), so building it exposes gaps in the API
- Runs in the browser, served by its own small server, which passes requests on to the API (see `README.md`)

## Starting points

### The existing interface (keep the spirit)
- Monospace (Courier, 12px), one 660px column, white, almost no chrome
- Top bar of plain text links: NEW | NOW | RECENT | SEARCH
- A tag cloud for the current results, sized by count
- Entries shown in full as one continuous stream, with infinite scroll
- Per entry: editable date, place (linked to a map), a tags field, and glyph controls: `#` permalink, `⏲` versions, `x` delete, `□` edit, and `▣` save
- Click to edit in place; plain text, with links (including `nh/` links) made clickable
- Images and PDFs shown inline
- A new entry picks up the browser's location
- Search syntax: comma-separated tags, `+required`, `-excluded`, and `"phrase"`
- Saving requires at least one tag

### Apple Notes (borrow the structure)
- A sidebar list with date, title, and a preview line; pinned notes at the top
- A main pane for one note, edited in place
- Checklists that tick with a click
- Search narrows the sidebar as you type
- Attachments inline: images, PDFs, audio, and drawings
- Folders (probably not needed; tags do that job)

## Layout (second sketch)
```
+---------------------+-------------------------------------------+
| + ⌕ [             ] | + macrophones  grant  nyc  (12)  ▽        |
+---------------------+-------------------------------------------+
| ^ pinned entry      | [ ] – [ ]  in [ ]  ⌕ [ ]  ×   (from ▽)    |
| ^ pinned search     | ----------------------------------------- |
| ------------------- |                                           |
| 11-24  first line   | 2026-11-24 09:02 ⌖   grant nyc  △ # ⧉ ⏲ x |
| 11-23  first line   | entry content (markdown)...               |
| 11-22  first line   | - [ ] checklist item                      |
| ...                 | ----------------------------------------- |
|                     | 2026-11-20 14:10     grant      △ # ⧉ ⏲ x |
|                     | an earlier entry in the stream...         |
+---------------------+-------------------------------------------+
```

- The header is split at the sidebar line: the left part is global (new entry, search), and the right part belongs to the stream (add to it, tags, count, filter)
- When the tags don't fit, they scroll sideways; the count and the filter icon always stay in view

## Streams
- The main pane is a scrolling stream of entries, newest first, like the existing interface; not one entry at a time
- Two situations: a single entry edited a lot (e.g. NOW, which is just a pinned entry with nothing special in the interface), which is a stream of one, and a run of related entries best read as a stream
- Tags produce streams
- A search also produces a stream, and can be pinned; pinning is enough, with no separate saving of searches
- RECENT is the "everything" stream: all entries in time order
- One entry can belong to several streams, through its tags

### Which stream an entry opens ("smart" membership)
- Clicking an entry opens the stream of entries that share enough of its tags: between "any" and "all", with no primary tag
- Each tag is weighted by rarity: a tag on thousands of entries (`music`, `now`) counts for little, and a tag on a dozen (`macrophones`, `grant`) counts for a lot
- An entry is in the stream if the weight of the tags it shares with the clicked entry passes a threshold: one shared rare tag gets it in, one shared common tag doesn't
- Auto-generated tags count for less than manual ones
- Membership is all that's "smart": the stream is still shown in time order
- No AI, so it's predictable and explainable: each entry in the stream can show which tags pulled it in
- The clicked entry's tags appear as chips in the stream's header; click one for just that tag's stream, or toggle chips on and off to widen or narrow it
- Gotcha: the stream depends on which entry was clicked, so two entries from the same project with slightly different tags give slightly different streams; the chips make that visible
- The threshold needs tuning against real data, on his machine
- Later option: mix in similarity of meaning (embeddings), so related entries join even with different tags; smarter, but less predictable for a stream, so possibly a separate "related" view instead

### Searching for streams vs. searching within a stream
- Searching for: the top search box; the sidebar shows matching entries, and clicking one opens its stream; the search itself can be pinned as a stream
- Searching within: the funnel icon in the stream's header opens a filter that narrows only that stream, by time range, place, and text; it's hidden by default, the icon is filled in while a filter is on, and opening another stream clears it; its dates are always `2026-12-30` style, typed or picked from a calendar

## Views and interactions

### Sidebar
- Lists entries, not streams: pinned entries and pinned searches first, then recent entries
- New tags never add sidebar rows; one row per entry, like Notes
- Each row: date, first line or title, small markers for attachment types, and a processing badge ("transcribing")
- Search results replace the recent entries while a search is active, under the search text, with three glyphs on the line below it: `≡` (open it as a stream), `△`/`▲` (pin, unpin), and `×` (clear)
- Infinite scroll
- Up and down arrow keys move through it

### Stream pane
- The selected entry is highlighted within its stream
- Each entry: date and time (editable), place, tags (auto-generated ones marked as such), and glyph controls: `⌖` (map) one space after the time, then at the right edge the tags, `△` (pin), `#` (permalink), `⧉` (copy link), `⏲` (history), and `x` (delete), all in the date's color; no edit or save glyphs
- Click an entry's tags to edit them; auto-generated tags are in italics, and a click on one accepts it; a long list wraps onto more lines
- Content: migrated entries render as preformatted plain text, exactly as now; new entries render as markdown (a per-entry format flag)
- Conflict view if a save comes back as a conflict
- Attachments: image viewer, PDF (the browser's built-in viewer), and audio player with seeking; all attachments go above the entry's text; under each, `⤓` downloads it (the filename is hover text, and shows only for files with no preview)
- Generated text (`<transcript>` or `<ocr>` in the content) is drawn as a block with a border and a small label; text that isn't in the content is under its attachment, collapsible
- History expands under the entry, newest first; possibly a diff view, and restoring an old version
- "Linked from" (backlinks) per entry
- `#` is the entry's own URL
- Infinite scroll back through the stream

### Editing and saving
- No edit mode: click into an entry's text and start typing, like TextEdit; once anything changes, the entry shows "Edited"
- Editing is a plain-text markdown editor in place (a simple textarea to start)
- ⌘S saves and never closes the editor: the cursor stays where it was (decided 2026-12-27); switching context also saves (clicking another entry, opening another stream, or leaving the page)
- Each save is a version, so history stays deliberate
- Ticking a checkbox saves immediately, as its own version
- On the phone (no ⌘S), switching context covers saving
- ⌘Z undoes like a text editor; changes the app makes itself (ticking a checkbox, inserting text) must keep the browser's undo history intact; undo past a save goes through history
- Clicking a link follows it; clicking anywhere else in the text edits
- No explicit cancel: ⌘Z backs out changes, and history restores the last saved version; Esc never discards work
- ⌘S is intercepted so the browser's "Save Page As" doesn't open
- Closing the tab with unsaved changes saves on the way out; a local draft guards against a browser crash
- Date and tags save when you leave the field, as the current system already does

### New entry
- `+` in the header opens a blank entry, focused, with the browser's location
- Drag and drop files onto the pane to attach them
- Tags optional, since tagging becomes automatic
- A new entry with no text and no attachments is never saved, even if it has tags

### Search
- One box: the old syntax still works (tags, `+`, `-`, and `"phrase"`), and plain words search by keyword and meaning
- Filters: date range, place, type, and attachment type
- Results appear in the sidebar with snippets (see Streams for searching within a stream)

### Delete
- `x` deletes the whole entry, after a confirmation box
- Underneath it's a soft delete, with a trash view to restore from
- The entry leaves the screen right away; a blank new entry is just dropped, so it doesn't go to the trash

### Keyboard
- Keyboard first: new entry, ⌘S save, ⌘Z undo, search, and move through the sidebar

## Tech approach
- Plain JavaScript with no framework and no build step: a few readable files that call the JSON API
- A small number of stable libraries, loaded from local files: a markdown renderer, and later possibly a code-style editor; PDF and audio use the browser's built-in viewers
- Considered: htmx plus server-rendered pages in Python (very little JavaScript, mostly Python), but then the app no longer talks to the JSON API directly, which defeats building the app first to test the API
- Considered: a framework (React, Svelte, and the like), but it needs a build step and more machinery than one user needs

## Open questions
- Keep the monospace, minimal look?
- Keep the tag cloud, and where? (It could become a stream picker)
- How are places shown: just the name, or a small map?
- Where does the assistant's chat panel go, later?

## API implications (found while designing)
- A per-entry format (plain text or markdown), so migrated entries keep rendering as preformatted text
- Search by attachment type (image, PDF, or audio), not just whether an entry has attachments
- Restore an old version (saved as a new version)
- Tags optional on create
- Summaries need: first line or title, attachment types, and processing status
- A "stream for this entry" endpoint (or a search parameter like `like_tags_of=<id>`), computed on the server since it needs tag counts; returns entries in time order, each with the tags that pulled it in
- Tag weights by rarity, with auto-generated tags weighted lower
- Search within a stream: the same search, scoped to a stream, with time, place, and text filters
- Pinned searches: a small collection of pinned streams (queries), alongside pinned entries
