from contextlib import asynccontextmanager
from datetime import timezone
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
import store
from db import client, db, ensure_indexes
from tokens import digest

Id = Annotated[str, StringConstraints(pattern='^[0-9a-f]{24}$')]
Time = Annotated[AwareDatetime,
                 AfterValidator(lambda t: t.astimezone(timezone.utc))]
Limit = Annotated[int, Query(ge=1, le=200)]
Uploads = Annotated[list[UploadFile], File(alias='files')]
Bearer = Annotated[HTTPAuthorizationCredentials | None,
                   Depends(HTTPBearer(auto_error=False))]


@asynccontextmanager
async def lifespan(app):
    await ensure_indexes()
    yield
    await client.close()


app = FastAPI(title='now/here', lifespan=lifespan)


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


Read, Capture, Write = map(scope, ('read', 'capture', 'write'))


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
    source: Literal['desktop', 'mobile', 'vms', 'email', 'notes',
                    'remarkable']
    source_id: str | None = None


class Content(BaseModel):
    content: str
    base_version: int


class Meta(BaseModel):
    tags: list[str] = None
    type: str = None
    time: Time = None
    offset: int = None
    location: Location | None = None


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


async def visible(entry, token):
    if {'read', 'write'} & set(token['scopes']):
        return await store.full(entry)
    return {k: v for k, v in store.detail(entry).items()
            if k in ('id', 'attachments')}


@app.post('/api/entries')
async def create(data: NewEntry, token: Capture, response: Response):
    entry, created = await store.create(data.model_dump(), token['_id'])
    response.status_code = 201 if created else 200
    return await visible(entry, token)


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


@app.get('/api/trash')
async def trash(token: Read, cursor: str | None = None, limit: Limit = 40):
    return await store.trash(cursor, limit)


@app.get('/api/changes')
async def changes(token: Read, since: int = 0, limit: Limit = 100):
    return await store.changes(since, limit)
