# now/here stub API and desktop app

A fake API with invented entries, for building the desktop app before the real API exists. Everything is in memory and resets when the server restarts.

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
- Click into an entry's text to edit; ⌘S saves, and so does clicking elsewhere
- ⌘Z undoes while typing; ⏲ shows history and restores old versions
- Click an entry's tags to edit them; click a gray auto-tag to keep it
- In a stream, `n` (or "+ add to this stream") adds an entry tagged like the stream; NEW starts an entry on its own, and its stream appears once it's saved
- `/` jumps to search (when not typing); ↑ and ↓ move through the sidebar
- △ pins an entry, # is its permalink, x deletes it (restorable from trash)
- In the sidebar, ▲ unpins, and pinned rows can be dragged to reorder
- Drop files onto an entry to attach them
- Search uses the old syntax (tags, `+required`, `-excluded`, `"phrase"`); "pin" in the results header pins the search

## Files

- `server.py`: routes
- `store.py`: in-memory store, search, smart streams (`RARE_SHARE` and `AUTO_FACTOR` tune membership), versions, and merging
- `fixtures.py`: the invented entries and generated attachments
- `../interfaces/desktop/static/`: the app (plain HTML, CSS, and JavaScript; `vendor/marked.esm.js` renders markdown)
