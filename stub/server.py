from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import fixtures
from store import Conflict, NotFound, Store

APP_DIR = Path(__file__).resolve().parents[1] / 'interfaces/desktop/static'

entries, attachments, places, storage = fixtures.build()
store = Store(entries, attachments, places)
app = FastAPI(title='repa stub')


@app.middleware('http')
async def no_cache(request: Request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-cache'
    return response


class NewEntry(BaseModel):
    id: str | None = None
    content: str = ''
    format: str = 'markdown'
    tags: list[str] = []
    time: str | None = None
    offset: int = 0
    location: dict | None = None
    source: str = 'desktop'


class Content(BaseModel):
    content: str
    base_version: int


class Meta(BaseModel):
    pinned: bool | None = None
    tags: list[str] | None = None
    time: str | None = None
    offset: int | None = None
    place: str | None = None


class Tick(BaseModel):
    index: int
    checked: bool
    base_version: int


class PinnedSearch(BaseModel):
    q: str


class PinOrder(BaseModel):
    ids: list[str]


@app.exception_handler(NotFound)
def not_found(request: Request, exc: NotFound):
    return JSONResponse({'error': 'not_found', 'detail': str(exc)}, 404)


@app.exception_handler(Conflict)
def conflict(request: Request, exc: Conflict):
    return JSONResponse({'error': 'conflict', 'detail': 'entry changed',
                         'current': exc.current, 'yours': exc.yours}, 409)


@app.get('/api/entries')
def recent(cursor: str | None = None, limit: int = 40):
    return store.recent(cursor, limit)


@app.get('/api/pinned')
def pinned():
    return store.pinned()


@app.get('/api/entries/search')
def search(q: str, cursor: str | None = None, limit: int = 40):
    return store.search(q, cursor, limit)


@app.get('/api/stream')
def stream(like: str | None = None, tags: str | None = None,
           q: str | None = None, start: str | None = None,
           end: str | None = None, place: str | None = None,
           source: str | None = None, text: str | None = None,
           cursor: str | None = None, limit: int = 30):
    return store.stream(like, tags.split(',') if tags else None, q, start,
                        end, place, source, text, cursor, limit)


@app.get('/api/entries/{entry_id}')
def entry(entry_id: str):
    return store.full(store.get(entry_id))


@app.post('/api/entries')
def create(data: NewEntry):
    return store.create(data.model_dump())


@app.put('/api/entries/{entry_id}/content')
def content(entry_id: str, data: Content):
    return store.update_content(entry_id, data.content, data.base_version)


@app.patch('/api/entries/{entry_id}')
def meta(entry_id: str, data: Meta):
    return store.patch(entry_id, data.model_dump(exclude_unset=True))


@app.post('/api/entries/{entry_id}/checklist')
def checklist(entry_id: str, data: Tick):
    return store.checklist(entry_id, data.index, data.checked,
                           data.base_version)


@app.delete('/api/entries/{entry_id}')
def delete(entry_id: str):
    return store.delete(entry_id)


@app.post('/api/entries/{entry_id}/restore')
def restore(entry_id: str):
    return store.restore(entry_id)


@app.get('/api/trash')
def trash():
    return store.trash()


@app.get('/api/entries/{entry_id}/history')
def history(entry_id: str):
    return store.history(entry_id)


@app.post('/api/entries/{entry_id}/reprocess')
def reprocess(entry_id: str):
    return store.reprocess(entry_id)


@app.post('/api/entries/{entry_id}/attachments')
async def attach(entry_id: str, files: list[UploadFile] = File(...)):
    store.get(entry_id)
    for upload in files:
        path = storage / f'{entry_id}-{Path(upload.filename).name}'
        path.write_bytes(await upload.read())
        content_type = upload.content_type or 'application/octet-stream'
        result = store.attach(entry_id, upload.filename, content_type,
                              str(path))
    return result


@app.get('/api/attachments/{attachment_id}')
def attachment(attachment_id: str):
    a = store.attachments.get(attachment_id)
    if not a:
        raise NotFound(attachment_id)
    return FileResponse(a['path'], media_type=a['content_type'],
                        filename=a['filename'],
                        content_disposition_type='inline')


@app.get('/api/tags')
def tags():
    return {'items': store.tags()}


@app.get('/api/places')
def list_places():
    return {'items': store.places}


@app.post('/api/pinned-searches')
def pin_search(data: PinnedSearch):
    return store.pin_search(data.q)


@app.delete('/api/pins/{pin_id}')
def unpin(pin_id: str):
    return store.unpin(pin_id)


@app.put('/api/pins/order')
def reorder_pins(data: PinOrder):
    return store.reorder_pins(data.ids)


app.mount('/', StaticFiles(directory=APP_DIR, html=True), name='app')
