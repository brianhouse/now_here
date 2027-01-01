import math
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import diff_match_patch

AUTO_FACTOR = 0.5
RARE_SHARE = 0.2
THRESHOLD = math.log(1 / RARE_SHARE) + 0.1
PLACE_RADIUS_KM = 2
TASK = re.compile(r'^(\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\]', re.M)
FENCE = re.compile(r'^\s*(```|~~~)', re.M)
LINK = re.compile(r'\b(?:repa|nh)/([0-9a-f]{24})\b')
SOURCE = 'source:'
QUOTED = re.compile(r'"([^"]+)"')

dmp = diff_match_patch.diff_match_patch()


class Conflict(Exception):
    def __init__(self, current, yours):
        self.current = current
        self.yours = yours


class NotFound(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def new_id():
    return f'{int(time.time()):08x}{secrets.token_hex(8)}'


def kind_of(content_type):
    return next((k for k in ('image', 'audio') if content_type.startswith(k)),
                'pdf' if content_type == 'application/pdf' else 'file')


def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def local_date(e):
    when = datetime.fromisoformat(e['time']) + timedelta(minutes=e['offset'])
    return when.date().isoformat()


def task_spans(content):
    fences = [m.start() for m in FENCE.finditer(content)]
    blocks = list(zip(fences[::2], fences[1::2] + [len(content)]))
    return [m for m in TASK.finditer(content)
            if not any(a <= m.start() <= b for a, b in blocks)]


def preview(content):
    line = next((s.strip() for s in content.splitlines() if s.strip()), '')
    return re.sub(r'^(#+|[-*+]\s+\[[ xX]\]|[-*+>]|\d+[.)])\s*', '', line)[:90]


class Store:
    def __init__(self, entries, attachments, places):
        self.entries = {e['id']: e for e in entries}
        self.attachments = {a['id']: a for a in attachments}
        self.places = places
        self.pins = [{'id': new_id(), 'kind': 'entry', 'entry': e['id']}
                     for e in entries if e['pinned']]

    def get(self, entry_id):
        if entry_id not in self.entries:
            raise NotFound(entry_id)
        return self.entries[entry_id]

    def live(self):
        return [e for e in self.entries.values() if not e['deleted']]

    def place(self, location):
        if not location:
            return None
        point = (location['lat'], location['lon'])
        near = [(distance_km(point, (p['lat'], p['lon'])), p)
                for p in self.places]
        dist, best = min(near, key=lambda d: d[0])
        return best['name'] if dist <= PLACE_RADIUS_KM else None

    def settle(self, e):
        status = e['status']
        if status['state'] == 'queued' and time.time() - status.get(
                'since', 0) > 3:
            e['status'] = {'state': 'done'}
        return e['status']

    def summary(self, e):
        self.settle(e)
        return {
            'id': e['id'],
            'time': e['time'],
            'offset': e['offset'],
            'preview': preview(e['content']),
            'tags': e['tags'],
            'attachment_types': sorted({self.attachments[a]['kind']
                                        for a in e['attachments']}),
            'pinned': bool(e['pinned']),
            'status': e['status']['state'],
            'format': e['format'],
        }

    def full(self, e):
        links = LINK.findall(e['content'])
        backlinks = [self.summary(o) for o in self.live()
                     if e['id'] in LINK.findall(o['content'])]
        return {
            **self.summary(e),
            'content': e['content'],
            'place': e['place'],
            'location': e['location'],
            'version': e['version'],
            'status': e['status'],
            'attachments': [self.attachment_meta(self.attachments[a])
                            for a in e['attachments']],
            'links': links,
            'backlinks': backlinks,
            'deleted': e['deleted'],
            'source': e['source'],
        }

    def attachment_meta(self, a):
        return {k: a[k] for k in ('id', 'kind', 'filename', 'content_type',
                                  'transcript')}

    def page(self, items, cursor, limit):
        items = sorted(items, key=lambda e: (e['time'], e['id']), reverse=True)
        if cursor:
            items = [e for e in items if f"{e['time']}|{e['id']}" < cursor]
        chunk = items[:limit]
        more = len(items) > limit
        last = chunk[-1] if more else None
        return chunk, f"{last['time']}|{last['id']}" if last else None

    def recent(self, cursor=None, limit=40):
        chunk, nxt = self.page([e for e in self.live() if not e['pinned']],
                               cursor, limit)
        return {'items': [self.summary(e) for e in chunk], 'next_cursor': nxt}

    def pinned(self):
        items = []
        for pin in self.pins:
            if pin['kind'] == 'search':
                items.append({'kind': 'search', 'pin': pin['id'],
                              'q': pin['q']})
            elif not self.entries[pin['entry']]['deleted']:
                items.append({'kind': 'entry', 'pin': pin['id'],
                              **self.summary(self.entries[pin['entry']])})
        return {'items': items}

    def pin_entry(self, e, pinned):
        self.pins = [p for p in self.pins if p.get('entry') != e['id']]
        e['pinned'] = now() if pinned else None
        if pinned:
            self.pins.append({'id': new_id(), 'kind': 'entry',
                              'entry': e['id']})

    def tag_names(self, e):
        return {t['name'] for t in e['tags']}

    def known_tags(self):
        return {t['name'] for e in self.live() for t in e['tags']}

    def parse(self, q):
        phrases = QUOTED.findall(q)
        known = self.known_tags()
        query = {'any': set(), 'all': set(), 'none': set(),
                 'phrases': [p.lower() for p in phrases], 'words': [],
                 'sources': set()}
        for token in re.split(r'[,\s]+', QUOTED.sub(' ', q)):
            token = token.strip().lower()
            if not token:
                continue
            if token.startswith(SOURCE):
                query['sources'].add(token.removeprefix(SOURCE))
            elif token[0] in '+-' and len(token) > 1:
                query['all' if token[0] == '+' else 'none'].add(token[1:])
            elif token in known:
                query['any'].add(token)
            else:
                query['words'].append(token)
        return query

    def matches(self, e, query):
        tags = self.tag_names(e)
        text = (e['content'] + ' ' + ' '.join(tags)).lower()
        return ((not query['any'] or tags & query['any'])
                and query['all'] <= tags
                and not tags & query['none']
                and (not query['sources'] or e['source'] in query['sources'])
                and all(p in text for p in query['phrases'])
                and all(w in text for w in query['words']))

    def search(self, q, cursor=None, limit=40):
        query = self.parse(q)
        hits = [e for e in self.live() if self.matches(e, query)]
        chunk, nxt = self.page(hits, cursor, limit)
        return {'items': [self.summary(e) for e in chunk], 'next_cursor': nxt,
                'mode_used': 'keyword',
                'note': 'semantic search is not available in the stub'}

    def weights(self):
        live = self.live()
        counts = {}
        for e in live:
            for name in self.tag_names(e):
                counts[name] = counts.get(name, 0) + 1
        return {name: math.log(len(live) / n) + 0.1
                for name, n in counts.items()}

    def factors(self, e):
        return {t['name']: AUTO_FACTOR if t['auto'] else 1 for t in e['tags']}

    def smart(self, active, origin):
        weights = self.weights()
        mine = {name: f for name, f in self.factors(origin).items()
                if name in active} if origin else dict.fromkeys(active, 1)
        if len(mine) == 1:
            name = next(iter(mine))
            yield from ((e, [name]) for e in self.live()
                        if name in self.tag_names(e))
            return
        need = min(THRESHOLD,
                   sum(weights.get(n, 0) * f for n, f in mine.items()))
        for e in self.live():
            theirs = self.factors(e)
            shared = [n for n in mine if n in theirs]
            score = sum(weights[n] * min(mine[n], theirs[n]) for n in shared)
            if shared and score >= need - 1e-9:
                yield e, shared

    def stream(self, like=None, tags=None, q=None, start=None, end=None,
               place=None, source=None, text=None, cursor=None, limit=30):
        stream_tags = []
        if q:
            query = self.parse(q)
            stream_tags = sorted(query['any'] | query['all'])
            hits = [(e, sorted(self.tag_names(e) & (query['any']
                                                    | query['all'])))
                    for e in self.live() if self.matches(e, query)]
        elif like or tags:
            origin = self.get(like) if like else None
            active = set(tags) if tags else self.tag_names(origin)
            stream_tags = sorted(active)
            hits = list(self.smart(active, origin))
            if origin and not any(e is origin for e, _ in hits):
                hits.append((origin, []))
        else:
            hits = [(e, []) for e in self.live()]
        words = (text or '').lower().split()
        hits = [(e, m) for e, m in hits
                if (not start or local_date(e) >= start)
                and (not end or local_date(e) <= end)
                and (not place or e['place'] == place)
                and (not source or e['source'] == source)
                and all(w in e['content'].lower() for w in words)]
        matched = {e['id']: m for e, m in hits}
        chunk, nxt = self.page([e for e, _ in hits], cursor, limit)
        return {'items': [{**self.full(e), 'matched': matched[e['id']]}
                          for e in chunk],
                'next_cursor': nxt, 'total': len(hits),
                'stream_tags': stream_tags}

    def commit(self, e, content):
        e['content'] = content
        e['version'] += 1
        e['versions'].append({'version': e['version'], 'time': now(),
                              'content': content})
        e['status'] = {'state': 'queued', 'since': time.time()}

    def create(self, data):
        entry_id = data.get('id') or new_id()
        if entry_id in self.entries:
            return self.full(self.entries[entry_id])
        location = data.get('location')
        e = {
            'id': entry_id,
            'time': data.get('time') or now(),
            'offset': data.get('offset', 0),
            'content': '',
            'format': data.get('format', 'markdown'),
            'tags': [{'name': t, 'auto': False} for t in data.get('tags', [])],
            'location': location,
            'place': data.get('place') or self.place(location),
            'pinned': None,
            'version': 0,
            'versions': [],
            'status': {'state': 'queued', 'since': time.time()},
            'attachments': [],
            'deleted': None,
            'source': data.get('source', 'desktop'),
        }
        self.commit(e, data.get('content', ''))
        self.entries[entry_id] = e
        return self.full(e)

    def update_content(self, entry_id, content, base_version):
        e = self.get(entry_id)
        if content == e['content']:
            return {**self.full(e), 'merged': False}
        if base_version == e['version']:
            self.commit(e, content)
            return {**self.full(e), 'merged': False}
        base = next((v['content'] for v in e['versions']
                     if v['version'] == base_version), None)
        if base is None:
            raise Conflict(self.full(e), content)
        merged, ok = dmp.patch_apply(dmp.patch_make(base, content),
                                     e['content'])
        if not all(ok):
            raise Conflict(self.full(e), content)
        self.commit(e, merged)
        return {**self.full(e), 'merged': True}

    def patch(self, entry_id, data):
        e = self.get(entry_id)
        if 'pinned' in data:
            self.pin_entry(e, data['pinned'])
        if 'tags' in data:
            manual = [t.strip().lower() for t in data['tags'] if t.strip()]
            auto = [t for t in e['tags']
                    if t['auto'] and t['name'] not in manual]
            e['tags'] = [{'name': t, 'auto': False}
                         for t in dict.fromkeys(manual)] + auto
        if 'time' in data:
            e['time'] = data['time']
        if 'offset' in data:
            e['offset'] = data['offset']
        if 'place' in data:
            e['place'] = data['place'] or None
        return self.full(e)

    def checklist(self, entry_id, index, checked, base_version):
        e = self.get(entry_id)
        if base_version != e['version']:
            raise Conflict(self.full(e), None)
        spans = task_spans(e['content'])
        if index >= len(spans):
            raise NotFound(f'checklist item {index}')
        m = spans[index]
        mark = 'x' if checked else ' '
        content = (e['content'][:m.start(2)] + mark
                   + e['content'][m.end(2):])
        self.commit(e, content)
        return self.full(e)

    def delete(self, entry_id):
        e = self.get(entry_id)
        e['deleted'] = now()
        return self.full(e)

    def restore(self, entry_id):
        e = self.get(entry_id)
        e['deleted'] = None
        return self.full(e)

    def trash(self):
        gone = sorted((e for e in self.entries.values() if e['deleted']),
                      key=lambda e: e['deleted'], reverse=True)
        return {'items': [self.full(e) for e in gone], 'next_cursor': None}

    def history(self, entry_id):
        e = self.get(entry_id)
        return {'items': e['versions'][::-1], 'next_cursor': None}

    def reprocess(self, entry_id):
        e = self.get(entry_id)
        e['status'] = {'state': 'queued', 'since': time.time()}
        return self.full(e)

    def attach(self, entry_id, filename, content_type, path):
        e = self.get(entry_id)
        a = {'id': new_id(), 'entry': entry_id, 'kind': kind_of(content_type),
             'filename': filename, 'content_type': content_type, 'path': path,
             'transcript': None}
        self.attachments[a['id']] = a
        e['attachments'].append(a['id'])
        e['status'] = {'state': 'queued', 'since': time.time()}
        return self.full(e)

    def tags(self):
        counts = {}
        for e in self.live():
            for t in e['tags']:
                c = counts.setdefault(t['name'], {'name': t['name'],
                                                  'count': 0, 'auto': 0})
                c['count'] += 1
                c['auto'] += t['auto']
        return sorted(counts.values(), key=lambda c: -c['count'])

    def pin_search(self, q):
        pin = {'id': new_id(), 'kind': 'search', 'q': q}
        self.pins.append(pin)
        return self.pinned()

    def unpin(self, pin_id):
        for pin in self.pins:
            if pin['id'] == pin_id and pin['kind'] == 'entry':
                self.entries[pin['entry']]['pinned'] = None
        self.pins = [p for p in self.pins if p['id'] != pin_id]
        return self.pinned()

    def reorder_pins(self, pin_ids):
        rank = {pin_id: n for n, pin_id in enumerate(pin_ids)}
        self.pins.sort(key=lambda p: rank.get(p['id'], len(rank)))
        return self.pinned()
