# repa stub API

A fake API with invented entries, for trying the desktop app and the importers without real data. It also serves the desktop app. Everything is in memory and resets when the server restarts.

## Run it

Needs Python 3.10 or newer.

```
cd stub
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/uvicorn server:app --port 8765
```

Then open http://localhost:8765 in a browser.

## Using the app

- It opens on the first pinned entry (NOW)
- Click into an entry's text to edit. ⌘S saves and keeps the editor open, and clicking elsewhere also saves.
- ⌘Z undoes while typing; ⏲ shows history and restores old versions
- Click an entry's tags to edit them. Auto-tags are in italics, and a click on one keeps it.
- The `+` at the top left starts an entry on its own, and its stream appears once it's saved
- The `+` above a stream (or `n`) adds an entry tagged like the stream
- Above a stream, click a tag to turn it off or on. The funnel shows filters for date, place, source, and text.
- `/` jumps to search (when not typing); ↑ and ↓ move through the sidebar
- △ pins an entry, # is its permalink, ⧉ copies its `repa/` link, ⌖ opens a map, and x deletes it (restorable from trash)
- In the sidebar, ▲ unpins, and pinned rows can be dragged to reorder
- Drop files onto an entry to attach them; ⤓ downloads one
- Search uses the old syntax (tags, `+required`, `-excluded`, `"phrase"`), plus `source:remarkable`, which finds entries by where they came from. Below the search text, ≡ opens the results as a stream, △ pins the search, and × clears it.

## Files

- `server.py`: routes
- `store.py`: in-memory store, search, smart streams (`RARE_SHARE` and `AUTO_FACTOR` tune membership), versions, and merging
- `fixtures.py`: the invented entries and generated attachments
- `../interfaces/desktop/static/`: the app (plain HTML, CSS, and JavaScript; `vendor/marked.esm.js` renders markdown)
