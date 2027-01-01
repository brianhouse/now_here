from contextlib import asynccontextmanager
from datetime import date, timezone
from http import HTTPStatus
from typing import Annotated, Literal

from bson import ObjectId
from fastapi import (Depends, FastAPI, File, HTTPException, Query, Response,
                     UploadFile)
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import (AfterValidator, AwareDatetime, BaseModel, Field,
                      StringConstraints)
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

import files
import lists
import store
from db import client, db, ensure_indexes
from tokens import digest

Id = Annotated[str, StringConstraints(pattern='^[0-9a-f]{24}$')]
Time = Annotated[AwareDatetime,
                 AfterValidator(lambda t: t.astimezone(timezone.utc))]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True,
                                       min_length=1)]
Step = Annotated[str, StringConstraints(pattern='^[a-z_]+$')]
Source = Literal['desktop', 'mobile', 'vms', 'email', 'notes', 'remarkable']
Limit = Annotated[int, Query(ge=1, le=200)]
Uploads = Annotated[list[UploadFile], File(alias='files')]
Bearer = Annotated[HTTPAuthorizationCredentials | None,
                   Depends(HTTPBearer(auto_error=False))]


@asynccontextmanager
async def lifespan(app):
    await ensure_indexes()
    yield
    await client.close()


app = FastAPI(title='repa', lifespan=lifespan)


def scope(needed):
    async def check(bearer: Bearer):
        token = bearer and await db.tokens.find_one(
            {'hash': digest(bearer.credentials)})
        if not token:
            raise HTTPException(401, 'missing or unknown token',
                                {'WWW-Authenticate': 'Bearer'})
        if not {needed, 'write'} & set(token['scopes']):
            raise HTTPException(403, f'needs the {needed} scope')
        return token
    return Annotated[dict, Depends(check)]


Read, Capture, Process, Write = map(
    scope, ('read', 'capture', 'process', 'write'))


class Location(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy: float | None = None


class NewEntry(BaseModel):
    id: Id = Field(default_factory=lambda: str(ObjectId()))
    content: str = ''
    tags: list[str] = []
    type: str = 'text'
    time: Time | None = None
    offset: int = 0
    location: Location | None = None
    source: Source
    source_id: str | None = None


class Content(BaseModel):
    content: str
    base_version: int


class Meta(BaseModel):
    pinned: bool = None
    tags: list[str] = None
    type: str = None
    time: Time = None
    offset: int = None
    location: Location | None = None


class Segment(BaseModel):
    start: float
    end: float
    speaker: str | None = None
    text: str


class Text(BaseModel):
    kind: Literal['ocr', 'transcript', 'extracted']
    text: str
    model: str | None = None
    segments: list[Segment] = []


class Working(BaseModel):
    state: Literal['running', 'done']
    step: str | None = None


class Failed(BaseModel):
    state: Literal['failed']
    step: str
    error: str


class Metadata(BaseModel):
    location: Location | None = None
    time: Time | None = None
    offset: int | None = None


class Embedding(BaseModel):
    model: str
    vector: list[float] = Field(min_length=1)


class Run(BaseModel):
    step: Step
    model: str | None


class Derived(BaseModel):
    stamp: Id
    status: Working | Failed = Field(None, discriminator='state')
    steps: list[Run] = None
    attachments: dict[Id, Metadata] = None
    tags: list[str] = None
    type: str = None
    type_confirmed: bool = None
    embedding: Embedding = None


class Search(BaseModel):
    q: str = Field(min_length=1)


class Order(BaseModel):
    ids: list[Id]


class Rename(BaseModel):
    old: Tag
    new: Tag


class NewPlace(BaseModel):
    name: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    radius: float = Field(2000, gt=0)


class Place(BaseModel):
    name: str = Field(None, min_length=1)
    lat: float = Field(None, ge=-90, le=90)
    lon: float = Field(None, ge=-180, le=180)
    radius: float = Field(None, gt=0)


def error(status, code, detail, headers=None, **extra):
    return JSONResponse(jsonable_encoder({'error': code, 'detail': detail,
                                          **extra}), status, headers)


@app.exception_handler(StarletteHTTPException)
def http_error(request, exc):
    code = HTTPStatus(exc.status_code).name.lower()
    return error(exc.status_code, code, exc.detail, exc.headers)


@app.exception_handler(RequestValidationError)
def invalid(request, exc):
    return error(422, 'invalid', '; '.join(
        f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()))


@app.exception_handler(store.NotFound)
def not_found(request, exc):
    return error(404, 'not_found', str(exc))


@app.exception_handler(store.Conflict)
async def conflict(request, exc):
    return error(409, 'conflict', 'entry changed', yours=exc.yours,
                 current=await store.full(exc.current))


@app.exception_handler(store.Stale)
def stale(request, exc):
    return error(409, 'stale', 'entry changed since this stamp')


async def visible(entry, token):
    if {'read', 'write'} & set(token['scopes']):
        return await store.full(entry)
    return {k: v for k, v in store.detail(entry, []).items()
            if k in ('id', 'attachments')}


@app.post('/api/entries')
async def create(data: NewEntry, token: Capture, response: Response):
    entry, created = await store.create(data.model_dump(), token['_id'])
    response.status_code = 201 if created else 200
    return await visible(entry, token)


@app.get('/api/entries')
async def recent(token: Read, cursor: str | None = None, limit: Limit = 40):
    return await lists.recent(cursor, limit)


@app.get('/api/entries/search')
async def search(q: str, token: Read, cursor: str | None = None,
                 limit: Limit = 40):
    return await lists.search(q, cursor, limit)


@app.get('/api/entries/{entry_id}')
async def entry(entry_id: Id, token: Read):
    return await store.full(await store.get(entry_id))


@app.put('/api/entries/{entry_id}/content')
async def content(entry_id: Id, data: Content, token: Write):
    entry, merged = await store.update_content(
        entry_id, data.content, data.base_version, token['_id'])
    return {**await store.full(entry), 'merged': merged}


@app.patch('/api/entries/{entry_id}')
async def meta(entry_id: Id, data: Meta, token: Write):
    return await store.full(await store.update_meta(
        entry_id, data.model_dump(exclude_unset=True)))


@app.delete('/api/entries/{entry_id}')
async def delete(entry_id: Id, token: Write):
    return await store.full(await store.set_deleted(entry_id, True))


@app.post('/api/entries/{entry_id}/restore')
async def restore(entry_id: Id, token: Write):
    return await store.full(await store.set_deleted(entry_id, False))


@app.post('/api/entries/{entry_id}/reprocess')
async def reprocess(entry_id: Id, token: Write):
    return await store.full(await store.reprocess(entry_id))


@app.get('/api/entries/{entry_id}/history')
async def history(entry_id: Id, token: Read, cursor: int | None = None,
                  limit: Limit = 40):
    return await store.history(entry_id, cursor, limit)


@app.post('/api/entries/{entry_id}/attachments')
async def attach(entry_id: Id, uploads: Uploads, token: Capture):
    await store.get(entry_id)
    saved = [await run_in_threadpool(files.save, u) for u in uploads]
    return await visible(await store.attach(entry_id, saved), token)


@app.delete('/api/entries/{entry_id}/attachments/{attachment_id}')
async def detach(entry_id: Id, attachment_id: Id, token: Write):
    return await store.full(await store.detach(entry_id, attachment_id))


@app.get('/api/attachments/{attachment_id}')
async def attachment(attachment_id: Id, token: Read):
    a = await store.attachment(attachment_id)
    safe = a['kind'] != 'file' and a['content_type'] != 'image/svg+xml'
    return FileResponse(
        files.original(a), media_type=a['content_type'],
        filename=a['filename'], headers={'X-Content-Type-Options': 'nosniff'},
        content_disposition_type='inline' if safe else 'attachment')


@app.get('/api/attachments/{attachment_id}/thumbnail')
async def thumbnail(attachment_id: Id, token: Read):
    a = await store.attachment(attachment_id)
    if not a['thumbnail']:
        raise store.NotFound(attachment_id)
    return FileResponse(files.thumbnail(a))


@app.get('/api/attachments/{attachment_id}/text')
async def text(attachment_id: Id, token: Read):
    a = await store.attachment(attachment_id)
    if 'text' not in a:
        raise store.NotFound(attachment_id)
    return {k: a['text'][k] for k in ('kind', 'text', 'model', 'segments',
                                      'in_content')}


@app.put('/api/attachments/{attachment_id}/text')
async def save_text(attachment_id: Id, data: Text, token: Process):
    return store.work(await store.save_text(
        attachment_id, data.model_dump(), token['_id']))


@app.get('/api/unprocessed')
async def unprocessed(token: Process, step: Step | None = None,
                      model: str | None = None, limit: Limit = 40):
    return await store.unprocessed(step, model, limit)


@app.patch('/api/entries/{entry_id}/derived')
async def derive(entry_id: Id, data: Derived, token: Process):
    fields = data.model_dump(include=data.model_fields_set)
    return store.work(await store.derive(entry_id, fields))


@app.get('/api/stream')
async def stream(token: Read, like: Id | None = None, tags: str | None = None,
                 q: str | None = None, start: date | None = None,
                 end: date | None = None, place: str | None = None,
                 source: Source | None = None, text: str | None = None,
                 cursor: str | None = None, limit: Limit = 30):
    return await lists.stream(like, tags.split(',') if tags else None, q,
                              start, end, place, source, text, cursor, limit)


@app.get('/api/pinned')
async def pinned(token: Read):
    return await lists.pinned()


@app.post('/api/pinned-searches')
async def pin_search(data: Search, token: Write):
    await lists.pin_search(data.q)
    return await lists.pinned()


@app.put('/api/pins/order')
async def order_pins(data: Order, token: Write):
    await lists.reorder(data.ids)
    return await lists.pinned()


@app.delete('/api/pins/{pin_id}')
async def unpin(pin_id: Id, token: Write):
    await lists.unpin(pin_id)
    return await lists.pinned()


@app.get('/api/tags')
async def tags(token: Read):
    return await lists.tags()


@app.post('/api/tags/rename')
async def rename_tag(data: Rename, token: Write):
    return await lists.rename_tag(data.old, data.new)


@app.get('/api/places')
async def places(token: Read):
    return await lists.places()


@app.post('/api/places', status_code=201)
async def add_place(data: NewPlace, token: Write):
    return await lists.add_place(data.model_dump())


@app.patch('/api/places/{place_id}')
async def update_place(place_id: Id, data: Place, token: Write):
    return await lists.update_place(place_id,
                                    data.model_dump(exclude_unset=True))


@app.delete('/api/places/{place_id}')
async def delete_place(place_id: Id, token: Write):
    await lists.delete_place(place_id)
    return await lists.places()


@app.get('/api/trash')
async def trash(token: Read, cursor: str | None = None, limit: Limit = 40):
    return await store.trash(cursor, limit)


@app.get('/api/changes')
async def changes(token: Read, since: int = 0, limit: Limit = 100):
    return await store.changes(since, limit)
