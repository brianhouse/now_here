import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId
from bson.binary import Binary, BinaryVectorDtype
from pymongo import DESCENDING, ReturnDocument
from tzfpy import get_tz

from db import client, db
from text import add_block, links, merge, preview, reverse_patch, rewind

EARTH_RADIUS = 6371000
SETTLE = timedelta(minutes=1)


class NotFound(Exception):
    pass


class Conflict(Exception):
    def __init__(self, current, yours):
        self.current = current
        self.yours = yours


class Stale(Exception):
    pass


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def tag_names(tags):
    return list(dict.fromkeys(t.strip().lower() for t in tags if t.strip()))


def merge_tags(manual, auto):
    return ([{'name': t, 'auto': False} for t in manual]
            + [{'name': t, 'auto': True} for t in auto if t not in manual])


def names(entry, auto):
    return [t['name'] for t in entry['tags'] if t['auto'] == auto]


def point(location):
    return location and {
        'type': 'Point', 'coordinates': [location['lon'], location['lat']],
        'accuracy': location.get('accuracy')}


def lat_lon(point):
    return point and {'lat': point['coordinates'][1],
                      'lon': point['coordinates'][0],
                      'accuracy': point['accuracy']}


def queued():
    return {'status': {'state': 'queued'}, 'stamp': ObjectId()}


def stamp(entry):
    return str(entry.get('stamp', entry['_id']))


async def transact(change):
    async with client.start_session() as session:
        return await session.with_transaction(change)


def position(entry, key):
    return f"{entry[key].isoformat()}|{entry['_id']}"


async def page(query, key, cursor, limit):
    if cursor:
        when, entry_id = cursor.split('|')
        when = datetime.fromisoformat(when)
        query = {'$and': [query, {'$or': [
            {key: {'$lt': when}},
            {key: when, '_id': {'$lt': ObjectId(entry_id)}}]}]}
    found = await db.entries.find(query).sort(
        [(key, DESCENDING), ('_id', DESCENDING)]).limit(limit + 1).to_list()
    items = found[:limit]
    return items, position(items[-1], key) if len(found) > limit else None


async def places():
    return await db.places.find().sort('name').to_list()


def distance(location, place):
    lon1, lat1, lon2, lat2 = map(math.radians, (
        *location['coordinates'], place['lon'], place['lat']))
    h = (math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2)
         * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS * math.asin(math.sqrt(h))


def place_name(location, places):
    near = [(distance(location, p), p) for p in places] if location else []
    return min(((d, p['name']) for d, p in near if d <= p['radius']),
               default=(None, None))[1]


def entry_location(entry):
    photos = [a['metadata']['location'] for a in entry['attachments']
              if a.get('metadata', {}).get('location')]
    if photos and not entry.get('location_set'):
        return photos[0]
    return entry['location']


def entry_offset(entry):
    location = entry_location(entry)
    zone = location and get_tz(*location['coordinates'])
    if not zone:
        return entry['offset']
    local = entry['time'].astimezone(ZoneInfo(zone))
    return int(local.utcoffset().total_seconds() // 60)


async def get(entry_id, session=None):
    entry = await db.entries.find_one({'_id': ObjectId(entry_id)},
                                      session=session)
    if not entry:
        raise NotFound(entry_id)
    return entry


async def save(entry, session, **fields):
    counter = await db.counters.find_one_and_update(
        {'_id': 'changes'}, {'$inc': {'n': 1}}, session=session,
        return_document=ReturnDocument.AFTER)
    entry |= fields | {'change': counter['n']}
    await db.entries.replace_one({'_id': entry['_id']}, entry, upsert=True,
                                 session=session)
    return entry


async def save_version(entry, content, author, session, **fields):
    version = entry['version'] + 1
    await db.versions.insert_one({
        'entry': entry['_id'], 'version': version, 'time': now(),
        'author': author, 'patch': reverse_patch(entry['content'], content)
    }, session=session)
    return await save(entry, session, content=content, version=version,
                      links=[ObjectId(i) for i in links(content)], **fields)


async def versions(entry, oldest, session=None):
    found = db.versions.find({
        'entry': entry['_id'],
        'version': {'$gte': oldest, '$lte': entry['version']}
    }, session=session).sort('version', DESCENDING)
    content, items = entry['content'], []
    async for v in found:
        items.append({'version': v['version'], 'time': v['time'],
                      'author': v['author'], 'content': content})
        content = rewind(content, v['patch'])
    return items


async def create(data, author):
    entry_id = ObjectId(data['id'])

    async def change(session):
        same = [{'_id': entry_id}]
        if data['source_id']:
            same.append({'source': data['source'],
                         'source_id': data['source_id']})
        if existing := await db.entries.find_one({'$or': same},
                                                 session=session):
            return existing, False
        entry = {
            '_id': entry_id, 'content': '', 'format': 'markdown',
            'tags': merge_tags(tag_names(data['tags']), []),
            'type': data['type'],
            'type_confirmed': True if data['type'] != 'text' else None,
            'time': data['time'] or now(), 'offset': data['offset'],
            'location': point(data['location']),
            'source': data['source'], 'source_id': data['source_id'],
            'attachments': [], 'version': 0, 'pinned': False,
            'deleted': None}
        return await save_version(entry, data['content'], author, session,
                                  **queued()), True
    return await transact(change)


async def update_content(entry_id, content, base_version, author):
    async def change(session):
        entry = await get(entry_id, session)
        text, merged = content, False
        if content != entry['content'] and base_version != entry['version']:
            base = (await versions(entry, base_version, session))[-1:]
            if not base or base[0]['version'] != base_version:
                raise Conflict(entry, content)
            text = merge(base[0]['content'], content, entry['content'])
            merged = True
            if text is None:
                raise Conflict(entry, content)
        if text != entry['content']:
            entry = await save_version(entry, text, author, session,
                                       **queued())
        return entry, merged
    return await transact(change)


async def add_pin(pin, session=None):
    last = await db.pins.find_one(sort=[('rank', DESCENDING)],
                                  session=session)
    await db.pins.insert_one({**pin, 'rank': last['rank'] + 1 if last else 0},
                             session=session)


async def update_meta(entry_id, data):
    async def change(session):
        entry = await get(entry_id, session)
        fields = dict(data)
        if 'tags' in data:
            fields['tags'] = merge_tags(tag_names(data['tags']),
                                        names(entry, auto=True))
        if 'type' in data:
            fields['type_confirmed'] = True
        if 'location' in data:
            fields |= {'location': point(data['location']),
                       'location_set': True}
        was = entry.get('pinned', False)
        if data.get('pinned', was) != was:
            if data['pinned']:
                await add_pin({'entry': entry['_id']}, session)
            else:
                await db.pins.delete_one({'entry': entry['_id']},
                                         session=session)
        return await save(entry, session, **fields)
    return await transact(change)


async def rename_tag(entry_id, old, new):
    async def change(session):
        entry = await get(entry_id, session)
        tags = {}
        for tag in entry['tags']:
            name = new if tag['name'] == old else tag['name']
            tags[name] = {'name': name, 'auto': tag['auto']
                          and tags.get(name, tag)['auto']}
        await save(entry, session, tags=list(tags.values()))
    await transact(change)


async def set_deleted(entry_id, deleted):
    async def change(session):
        entry = await get(entry_id, session)
        if bool(entry['deleted']) == deleted:
            return entry
        return await save(entry, session, deleted=now() if deleted else None)
    return await transact(change)


async def attach(entry_id, attachments):
    async def change(session):
        entry = await get(entry_id, session)
        return await save(entry, session, **queued(),
                          attachments=entry['attachments'] + attachments)
    return await transact(change)


async def detach(entry_id, attachment_id):
    async def change(session):
        entry = await get(entry_id, session)
        gone = [a for a in entry['attachments']
                if a['id'] == ObjectId(attachment_id)]
        if not gone:
            raise NotFound(attachment_id)
        return await save(
            entry, session, **queued(),
            attachments=[a for a in entry['attachments'] if a not in gone],
            removed=entry.get('removed', []) + gone)
    return await transact(change)


async def attachment(attachment_id):
    entry = await db.entries.find_one(
        {'attachments.id': ObjectId(attachment_id)}, {'attachments.$': 1})
    if not entry:
        raise NotFound(attachment_id)
    return entry['attachments'][0]


def lacking(step, model):
    missing = [{'steps.step': {'$ne': step}}]
    if model:
        runs = {'$filter': {'input': {'$ifNull': ['$steps', []]},
                            'cond': {'$eq': ['$$this.step', step]}}}
        newest = {'$last': {'$map': {'input': runs, 'in': '$$this.model'}}}
        missing.append({'$expr': {'$not': {'$in': [newest, [model, None]]}}})
    return {'status.state': 'done', '$or': missing}


async def unprocessed(step, model, limit):
    settled = ObjectId.from_datetime(now() - SETTLE)
    found = await db.entries.find({
        'deleted': None, 'stamp': {'$not': {'$gt': settled}},
        **(lacking(step, model) if step
           else {'status.state': {'$in': ['queued', 'running']}})
    }).sort('stamp').limit(limit).to_list()
    return {'items': [work(e) for e in found]}


async def reprocess(entry_id):
    async def change(session):
        entry = await get(entry_id, session)
        if entry['status']['state'] != 'failed':
            for a in entry['attachments']:
                if 'text' in a:
                    a['text']['redo'] = True
        return await save(entry, session, **queued())
    return await transact(change)


async def save_text(attachment_id, data, author):
    wanted = ObjectId(attachment_id)
    text, kind = data['text'].strip(), data['kind']

    async def change(session):
        entry = await db.entries.find_one({'attachments.id': wanted},
                                          session=session)
        if not entry:
            raise NotFound(attachment_id)
        a = next(a for a in entry['attachments'] if a['id'] == wanted)
        used = a.get('text', {}).get('in_content', False)
        add = bool(text) and kind != 'extracted' and not used
        a['text'] = data | {'in_content': used or add}
        if not add:
            return await save(entry, session)
        fields = {}
        if kind == 'ocr':
            manual = tag_names([*names(entry, auto=False), 'ocr'])
            fields = {'format': 'markdown',
                      'tags': merge_tags(manual, names(entry, auto=True))}
        return await save_version(
            entry, add_block(entry['content'], text, kind), author, session,
            **fields)
    return await transact(change)


async def derive(entry_id, data):
    async def change(session):
        entry = await get(entry_id, session)
        if data['stamp'] != stamp(entry):
            raise Stale(entry_id)
        fields = {}
        if 'status' in data:
            fields['status'] = {k: v for k, v in data['status'].items() if v}
        if 'steps' in data:
            fields['steps'] = entry.get('steps', []) + [
                run | {'time': now(), 'version': entry['version']}
                for run in data['steps']]
        if 'tags' in data:
            fields['tags'] = merge_tags(names(entry, auto=False),
                                        tag_names(data['tags']))
        if 'type' in data and not entry.get('type_confirmed'):
            fields |= {'type': data['type'],
                       'type_confirmed': data.get('type_confirmed', False)}
        if 'embedding' in data:
            fields['embedding'] = {
                'model': data['embedding']['model'],
                'vector': Binary.from_vector(data['embedding']['vector'],
                                             BinaryVectorDtype.FLOAT32)}
        for a in entry['attachments']:
            if metadata := data.get('attachments', {}).get(str(a['id'])):
                a['metadata'] = metadata | {
                    'location': point(metadata['location'])}
        return await save(entry, session, **fields)
    return await transact(change)


async def history(entry_id, cursor, limit):
    entry = await get(entry_id)
    newest = min(cursor - 1 if cursor else entry['version'], entry['version'])
    oldest = max(newest - limit + 1, 1)
    items = await versions(entry, oldest)
    return {'items': [v for v in items if v['version'] <= newest],
            'next_cursor': oldest if oldest > 1 else None}


async def trash(cursor, limit):
    entries, following = await page({'deleted': {'$ne': None}}, 'deleted',
                                    cursor, limit)
    known = await places()
    return {'items': [detail(e, known) for e in entries],
            'next_cursor': following}


async def changes(since, limit):
    found = await db.entries.find({'change': {'$gt': since}}).sort(
        'change').limit(limit).to_list()
    known = await places()
    return {'items': [detail(e, known) for e in found],
            'counter': found[-1]['change'] if found else since}


def summary(entry):
    return {
        'id': str(entry['_id']),
        **{k: entry[k] for k in ('time', 'tags', 'type', 'format')},
        'offset': entry_offset(entry),
        'preview': preview(entry['content']),
        'attachment_types': sorted({a['kind'] for a in entry['attachments']}),
        'thumbnail': next((str(a['id']) for a in entry['attachments']
                           if a['thumbnail']), None),
        'pinned': entry.get('pinned', False),
        'status': entry['status']['state']}


def file_info(attachment):
    return {'id': str(attachment['id']), **{k: attachment[k] for k in (
        'kind', 'filename', 'content_type', 'size', 'thumbnail')}}


def file_detail(attachment):
    text, metadata = attachment.get('text'), attachment.get('metadata')
    return {
        **file_info(attachment),
        'transcript': text['text'] if text and not text['in_content']
        else None,
        'metadata': metadata and metadata | {
            'location': lat_lon(metadata['location'])}}


def work(entry):
    return {
        'id': str(entry['_id']), 'stamp': stamp(entry),
        **{k: entry[k] for k in ('source', 'type', 'status')},
        'steps': entry.get('steps', []),
        'attachments': [
            {**file_info(a),
             'text_done': 'text' in a and not a['text'].get('redo', False),
             'metadata_done': 'metadata' in a}
            for a in entry['attachments']]}


def detail(entry, places):
    return {
        **summary(entry),
        **{k: entry[k] for k in ('content', 'version', 'status', 'deleted',
                                 'source')},
        'type_confirmed': entry.get('type_confirmed'),
        'steps': entry.get('steps', []),
        'attachments': [file_detail(a) for a in entry['attachments']],
        'place': place_name(entry_location(entry), places),
        'location': lat_lon(entry_location(entry)),
        'links': [str(i) for i in entry['links']]}


async def full(entry):
    linking = await db.entries.find(
        {'links': entry['_id'], 'deleted': None}).sort(
        [('time', DESCENDING), ('_id', DESCENDING)]).to_list()
    return {**detail(entry, await places()),
            'backlinks': [summary(e) for e in linking]}
