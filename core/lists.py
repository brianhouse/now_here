import math
import re
from datetime import timedelta

from bson import ObjectId
from pymongo import ReturnDocument

import store
from db import db
from text import MARKER

AUTO_FACTOR = 0.5
RARE_SHARE = 0.2
THRESHOLD = math.log(1 / RARE_SHARE) + 0.1
QUOTED = re.compile(r'"([^"]+)"')
LIVE = {'deleted': None}
OCR_TAG = 'ocr'
SOURCE = 'source:'


def tag_names(entry):
    return {t['name'] for t in entry['tags']}


def factors(entry):
    return {t['name']: AUTO_FACTOR if t['auto'] else 1 for t in entry['tags']}


def local_date(entry):
    offset = store.entry_offset(entry)
    return (entry['time'] + timedelta(minutes=offset)).date()


def pattern(text):
    return {'$regex': re.escape(text), '$options': 'i'}


def in_content(text):
    # skips the marker lines, so 'script' doesn't find every transcript
    return {'content': {
        '$regex': rf'{MARKER}(*SKIP)(*FAIL)|{re.escape(text)}',
        '$options': 'im'}}


def anywhere(text):
    return {'$or': [
        in_content(text), {'tags.name': pattern(text)},
        {'attachments': {'$elemMatch': {'text.in_content': False,
                                        'text.text': pattern(text)}}}]}


async def parse(q):
    tokens = [t for t in re.split(r'[,\s]+', QUOTED.sub(' ', q).lower()) if t]
    required = [t[1:] for t in tokens if t[0] == '+' and t[1:]]
    excluded = [t[1:] for t in tokens if t[0] == '-' and t[1:]]
    sources = [t.removeprefix(SOURCE) for t in tokens if t.startswith(SOURCE)]
    plain = [t for t in tokens if not t.startswith(SOURCE)
             and (t[0] not in '+-' or not t[1:])]
    used = await db.entries.distinct(
        'tags.name', LIVE | {'tags.name': {'$in': plain}})
    tags = [t for t in plain if t in used]
    words = [t for t in plain if t not in used] + QUOTED.findall(q)
    clauses = [LIVE] + [anywhere(w) for w in words]
    if tags:
        clauses.append({'tags.name': {'$in': tags}})
    if required:
        clauses.append({'tags.name': {'$all': required}})
    if excluded:
        clauses.append({'tags.name': {'$nin': excluded}})
    if sources:
        clauses.append({'source': {'$in': sources}})
    return {'$and': clauses}, {*tags, *required}


async def recent(cursor, limit):
    return await listing(LIVE | {'pinned': {'$ne': True}}, cursor, limit)


async def search(q, cursor, limit):
    query, _ = await parse(q)
    return {**await listing(query, cursor, limit), 'mode_used': 'keyword'}


async def listing(query, cursor, limit):
    entries, following = await store.page(query, 'time', cursor, limit)
    return {'items': [store.summary(e) for e in entries],
            'next_cursor': following}


async def rarity(name):
    total = await db.entries.count_documents(LIVE)
    count = await db.entries.count_documents(LIVE | {'tags.name': name})
    return math.log(max(total, 1) / max(count, 1)) + 0.1


async def smart(origin, active):
    if origin:
        mine = {name: factor for name, factor in factors(origin).items()
                if (name in active if active else name != OCR_TAG)}
    else:
        mine = dict.fromkeys(active, 1)
    weights = {name: await rarity(name) for name in mine}
    enough = min(THRESHOLD, sum(weights[n] * f for n, f in mine.items()))

    def match(entry):
        theirs = factors(entry)
        shared = [name for name in mine if name in theirs]
        score = sum(weights[n] * min(mine[n], theirs[n]) for n in shared)
        if (shared and (len(mine) == 1 or score >= enough - 1e-9)
                or origin and entry['_id'] == origin['_id']):
            return shared

    query = LIVE | {'tags.name': {'$in': list(mine)}}
    if origin:
        query = {'$or': [{'_id': origin['_id']}, query]}
    return query, set(active or mine), match


async def stream(like, tags, q, start, end, place, source, text, cursor,
                 limit):
    if q:
        query, wanted = await parse(q)

        def match(entry):
            return sorted(wanted & tag_names(entry))
    elif like or tags:
        origin = await store.get(like) if like else None
        query, wanted, match = await smart(origin, tags)
    else:
        query, wanted, match = LIVE, set(), lambda entry: []

    places = await store.places()
    narrow = [in_content(word) for word in (text or '').split()]
    if source:
        narrow.append({'source': source})
    fields = ('time', 'offset', 'tags', 'location', 'location_set',
              'attachments.metadata.location')
    matched = {}
    async for entry in db.entries.find({'$and': [query, *narrow]}, fields):
        shared = match(entry)
        if (shared is not None
                and (not start or local_date(entry) >= start)
                and (not end or local_date(entry) <= end)
                and (not place
                     or store.place_name(store.entry_location(entry), places)
                     == place)):
            matched[store.position(entry, 'time')] = entry['_id'], shared

    positions = sorted((p for p in matched if not cursor or p < cursor),
                       reverse=True)
    ids = dict(matched[p] for p in positions[:limit])
    entries = {e['_id']: e async for e in db.entries.find(
        {'_id': {'$in': list(ids)}})}
    return {'items': [{**await store.full(entries[i]), 'matched': shared}
                      for i, shared in ids.items()],
            'next_cursor': positions[limit - 1]
            if len(positions) > limit else None,
            'total': len(matched), 'stream_tags': sorted(wanted)}


async def tags():
    found = await db.entries.aggregate([
        {'$match': LIVE}, {'$unwind': '$tags'},
        {'$group': {'_id': '$tags.name', 'count': {'$sum': 1},
                    'auto': {'$sum': {'$toInt': '$tags.auto'}}}},
        {'$sort': {'count': -1, '_id': 1}},
        {'$project': {'_id': 0, 'name': '$_id', 'count': 1, 'auto': 1}}
    ])
    return {'items': await found.to_list()}


async def rename_tag(old, new):
    ids = await db.entries.distinct('_id', {'tags.name': old})
    for entry_id in ids:
        await store.rename_tag(entry_id, old, new)
    return {'renamed': len(ids)}


async def pinned():
    pins = await db.pins.find().sort([('rank', 1), ('_id', 1)]).to_list()
    entries = {e['_id']: e async for e in db.entries.find(
        LIVE | {'_id': {'$in': [p['entry'] for p in pins if 'entry' in p]}})}
    items = []
    for pin in pins:
        if 'q' in pin:
            items.append({'kind': 'search', 'pin': str(pin['_id']),
                          'q': pin['q']})
        elif entry := entries.get(pin['entry']):
            items.append({'kind': 'entry', 'pin': str(pin['_id']),
                          **store.summary(entry)})
    return {'items': items}


async def pin_search(q):
    await store.add_pin({'q': q})


async def unpin(pin_id):
    pin = await db.pins.find_one({'_id': ObjectId(pin_id)})
    if not pin:
        raise store.NotFound(pin_id)
    if 'entry' in pin:
        await store.update_meta(pin['entry'], {'pinned': False})
    else:
        await db.pins.delete_one(pin)


async def reorder(pin_ids):
    ranks = {ObjectId(pin_id): n for n, pin_id in enumerate(pin_ids)}

    async def change(session):
        pins = await db.pins.find(session=session).sort(
            [('rank', 1), ('_id', 1)]).to_list()
        pins.sort(key=lambda pin: ranks.get(pin['_id'], len(ranks)))
        for rank, pin in enumerate(pins):
            await db.pins.update_one({'_id': pin['_id']},
                                     {'$set': {'rank': rank}},
                                     session=session)
    await store.transact(change)


def place(found):
    return {'id': str(found['_id']),
            **{k: found[k] for k in ('name', 'lat', 'lon', 'radius')}}


async def places():
    return {'items': [place(p) for p in await store.places()]}


async def add_place(data):
    await db.places.insert_one(data)
    return place(data)


async def update_place(place_id, data):
    found = await db.places.find_one_and_update(
        {'_id': ObjectId(place_id)}, {'$set': data},
        return_document=ReturnDocument.AFTER)
    if not found:
        raise store.NotFound(place_id)
    return place(found)


async def delete_place(place_id):
    done = await db.places.delete_one({'_id': ObjectId(place_id)})
    if not done.deleted_count:
        raise store.NotFound(place_id)
