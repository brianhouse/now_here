"""Moves the old now/here entries into repa, and only reads from now/here.

transfer.py        adds every old entry that isn't in repa yet
transfer.py undo   removes everything that was transferred, and nothing else
"""
import asyncio
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import yaml
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from tzfpy import get_tz

import files
import store
from db import client, db
from server import Metadata
from text import links, reverse_patch, rewind

REPO = Path(__file__).resolve().parent.parent
sys.path.append(str(REPO / 'worker'))
import photo  # noqa: E402

OLD = Path.home() / 'Studio' / 'now_here'
IMAGES = OLD / 'static' / 'data' / 'images'
REPORT = REPO / 'data' / f'transfer-{datetime.now():%Y-%m-%d-%H%M%S}.txt'
ENTRY_URL = 'http://localhost:8767/#entry/'
DEFAULT_ZONE = 'America/New_York'
BASE32 = '0123456789bcdefghjkmnpqrstuvwxyz'
SOURCES = {'_remarkable': 'remarkable', '_email': 'email',
           '_notes_app': 'notes'}
NO_LOCATION = ('', 'none', 'null', 'undefined')
TRANSFERRED = {'transferred': {'$exists': True}}

places = yaml.safe_load((OLD / 'places.yaml').read_text())
report = defaultdict(list)


def decode(geohash):
    bits = ''.join(f'{BASE32.index(c):05b}' for c in geohash)

    def middle(bits, limit):
        half = limit / 2 ** len(bits)
        return (2 * int(bits, 2) + 1) * half - limit, half

    (lon, half_width), (lat, half_height) = (middle(bits[::2], 180),
                                             middle(bits[1::2], 90))
    return {'lat': lat, 'lon': lon}, half_width, half_height


def simplify(name):
    return re.sub(r'[\W_]', '', name).lower()


known = {simplify(name): store.point(decode(geohash)[0])
         for name, geohash in places['name_to_hash'].items()}


def square(geohash, name):
    center, half_width, half_height = decode(geohash)
    radius = max(store.distance(store.point(center), {
        'lat': center['lat'] + side * half_height,
        'lon': center['lon'] + half_width}) for side in (-1, 1))
    return {'name': name, **center, 'radius': round(radius) + 1,
            'transferred': True}


def locate(old):
    text = str(old.get('location') or '').strip()
    if text.lower() in NO_LOCATION:
        return None, None
    if len(text) == 12 and set(text) <= set(BASE32):
        return store.point(decode(text)[0]), None
    if simplify(text) in known:
        return known[simplify(text)], None
    return None, text


def file_path(old):
    if name := str(old.get('image') or ''):
        return IMAGES / name[-1] / (name + ('.pdf' if old.get('pdf')
                                            else '.png'))


def read_photo(path):
    found = Metadata(**photo.read(path.read_bytes())).model_dump()
    return found | {'location': store.point(found['location'])}


def copy(path):
    with path.open('rb') as f:
        return files.save(SimpleNamespace(filename=path.name, file=f,
                                          content_type=None))


def moment(t, zone):
    clock = datetime.fromtimestamp(t, timezone.utc)
    return clock.replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)


def history(old, zone):
    content = old['content']
    for _, patch in reversed(old['patches']):
        content = rewind(content, patch)
    edits = [(moment(t, zone), patch) for t, patch in old['patches']]
    created = min([old['_id'].generation_time] + [time for time, _ in edits])
    return [{'entry': old['_id'], 'version': version, 'time': time,
             'author': 'now_here', 'patch': patch}
            for version, (time, patch) in enumerate(
                [(created, reverse_patch('', content)), *edits], 1)]


def note(title, old, detail=''):
    when = datetime.fromtimestamp(old.get('t') or 0, timezone.utc)
    report[title].append(f"{when:%Y-%m-%d}  {ENTRY_URL}{old['_id']}  {detail}")


async def transfer(old):
    location, unknown_place = locate(old)
    metadata = {}
    path = file_path(old)
    if path and not path.exists():
        note('Missing files', old, path.name)
        path = None
    if path and path.suffix == '.png':
        try:
            metadata = {'metadata': read_photo(path)}
        except Exception as e:
            note('Photo details that could not be read', old, repr(e))
    photo_location = metadata and metadata['metadata']['location']
    if photo_location:
        note('Photos with a location', old)

    seen_at = photo_location or location
    zone = seen_at and get_tz(*seen_at['coordinates']) or DEFAULT_ZONE
    versions = history(old, zone)

    markers = [m for m in SOURCES if m in old['tags']]
    if not old.get('t'):
        note('Entries with no time (they get the time they were saved)', old)
        time = old['_id'].generation_time
    elif markers == ['_remarkable']:
        time = datetime.fromtimestamp(old['t'], timezone.utc)
    else:
        time = moment(old['t'], zone)
    offset = time.astimezone(ZoneInfo(zone)).utcoffset()

    attachments = [copy(path) | metadata] if path else []
    if attachments and not attachments[0]['thumbnail']:
        note('Files with no preview (possibly damaged)', old, path.name)

    content = old['content']
    if unknown_place:
        note('Locations that match no place (now the first line of the text)',
             old, unknown_place + (
                 '  (unclear: could be a geohash)'
                 if set(unknown_place) <= set(BASE32) else ''))
        content = '\n\n'.join(filter(None, (unknown_place, content)))

    entry = {
        '_id': old['_id'], 'content': old['content'], 'format': 'text',
        'tags': store.merge_tags(store.tag_names(
            t for t in old['tags'] if t not in SOURCES), []),
        'type': 'text', 'type_confirmed': None,
        'time': time, 'offset': int(offset.total_seconds() // 60),
        'location': location,
        'source': SOURCES[markers[0]] if markers else 'desktop',
        'source_id': None,
        'attachments': attachments,
        'version': len(versions), 'pinned': False, 'deleted': None,
        'links': [store.ObjectId(i) for i in links(old['content'])],
        'transferred': len(versions) + bool(unknown_place)}

    async def change(session):
        await db.versions.insert_many(versions, session=session)
        if unknown_place:
            await store.save_version(dict(entry), content, 'transfer',
                                     session, **store.queued())
        else:
            await store.save(dict(entry), session, **store.queued())
    await store.transact(change)
    return entry


def unused_files(entries):
    used = {file_path(old) for old in entries}
    return sorted(str(p) for p in IMAGES.glob('*/*')
                  if p.suffix in ('.png', '.pdf') and p not in used)


async def run():
    mongo = yaml.safe_load((OLD / 'config.yaml').read_text())['mongo']
    source = MongoClient(mongo['host'], mongo['port'])[mongo['database']]
    blank = {'content': '', 'tags': [], 'patches': []}
    entries = [blank | old for old in source.entries.find().sort('t')]
    present = set(await db.entries.distinct('_id'))
    waiting = [old for old in entries if old['_id'] not in present]

    if not await db.places.find_one(TRANSFERRED):
        await db.places.insert_many(
            square(*item) for item in places['hash_to_name'].items())

    added, copied = Counter(), Counter()
    for n, old in enumerate(waiting, 1):
        print(f'\r{n:,} of {len(waiting):,}', end='', flush=True)
        try:
            entry = await transfer(old)
        except PyMongoError:
            raise
        except Exception as e:
            report['Failed, not in repa'].append(f"{old['_id']}  {e!r}")
            continue
        added[entry['source']] += 1
        copied.update(f"{a['kind']} files" for a in entry['attachments'])
    report['Files with no entry'] = unused_files(entries)

    sections = [f'{title}: {len(lines)}\n\n' + '\n'.join(lines)
                for title, lines in report.items() if lines]
    REPORT.write_text('\n\n\n'.join(sections) + '\n')

    print(f'\nnow/here: {len(entries):,} entries')
    print(f'repa: {await db.entries.count_documents(TRANSFERRED):,} '
          f'transferred, {sum(added.values()):,} of them in this run')
    for name, count in (added + copied).items():
        print(f'  {name}: {count:,}')
    print('To check:')
    for title, lines in report.items():
        print(f'  {title}: {len(lines):,}')
    print(f'The lists are in {REPORT}')


async def undo():
    edited = await db.entries.count_documents(
        TRANSFERRED | {'$expr': {'$gt': ['$version', '$transferred']}})
    total = await db.entries.count_documents(TRANSFERRED)
    print(f'{total:,} transferred entries, {edited:,} with text that changed '
          'in repa since')
    if input('Remove them from repa? Type yes: ') != 'yes':
        return
    ids = []
    async for entry in db.entries.find(TRANSFERRED):
        ids.append(entry['_id'])
        for a in entry['attachments'] + entry.get('removed', []):
            files.original(a).unlink(missing_ok=True)
            files.thumbnail(a).unlink(missing_ok=True)
    await db.pins.delete_many({'entry': {'$in': ids}})
    await db.versions.delete_many({'entry': {'$in': ids}})
    await db.places.delete_many(TRANSFERRED)
    await db.entries.delete_many(TRANSFERRED)
    print('removed')


async def main():
    match sys.argv[1:]:
        case []:
            await run()
        case ['undo']:
            await undo()
        case _:
            sys.exit(__doc__)
    await client.close()


if __name__ == '__main__':
    asyncio.run(main())
