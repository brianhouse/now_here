import math
import struct
import tempfile
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

PLACES = [
    {'name': 'amherst', 'lat': 42.3732, 'lon': -72.5199},
    {'name': 'easthampton', 'lat': 42.2668, 'lon': -72.6690},
    {'name': 'northampton', 'lat': 42.3251, 'lon': -72.6412},
    {'name': 'new york', 'lat': 40.7128, 'lon': -74.0060},
    {'name': 'denver', 'lat': 39.7392, 'lon': -104.9903},
]

NOW_V1 = """# now

- [ ] reply about the spring residency
- [ ] order more mic cable
- [ ] grades
"""

NOW_V2 = NOW_V1.replace('- [ ] grades', '- [x] grades\n- [ ] book flights')

NOW = """# now

- [x] reply about the spring residency
- [ ] order more mic cable
- [x] grades
- [ ] book flights
- [ ] sketch the stream sidebar for repa
- [ ] call about the furnace

Week is mostly teaching. Studio Thursday.
"""

ENTRIES = [
    ('now', '2026-11-23 08:12', -300, 'amherst', ['now'], [], 'markdown',
     NOW, {'pinned': True, 'versions': [NOW_V1, NOW_V2]}),
    ('groceries', '2026-11-22 17:40', -300, 'amherst', ['groceries'], [],
     'markdown', """# groceries

- [ ] oat milk
- [x] lemons
- [ ] rice
- [ ] coffee
- [ ] something for thursday dinner
""", {'pinned': True}),
    ('mac-sensor', '2026-11-21 15:05', -300, 'easthampton',
     ['macrophones', 'studio'], ['infrasound'], 'markdown',
     """Prototype sensor finally holding a stable baseline overnight.

The drift was the enclosure warming up, not the electronics. Next:

- [ ] insulate the second enclosure
- [x] log a full 24 hours
- [ ] compare against the weather station

See the earlier note on enclosures: repa/{enclosure}
""", {}),
    ('enclosure', '2026-11-12 11:30', -300, 'easthampton',
     ['macrophones', 'studio'], [], 'markdown',
     """Enclosure thoughts. Foam plus a long tube to the outside, so wind
noise gets filtered mechanically before it reaches the sensor.

Maybe a **soaker hose** array, like the old monitoring stations.
""", {}),
    ('grant-draft', '2026-11-20 21:15', -300, 'amherst',
     ['macrophones', 'grant'], [], 'markdown',
     """Grant draft, project description, second pass.

*Macrophones* listens to the atmosphere at frequencies below hearing and
brings them up into the audible range.

Budget still too high on fabrication. Guidelines attached.
""", {'attach': ['guidelines']}),
    ('grant-deadline', '2026-11-03 09:00', -300, 'amherst', ['grant'], [],
     'markdown', 'Deadline is the 15th. Letters due a week before.',
     {'source': 'email'}),
    ('grant-budget', '2026-10-28 13:20', -240, 'amherst',
     ['grant', 'macrophones'], ['budget'], 'markdown',
     """| item | cost |
|---|---|
| sensors | 1800 |
| enclosures | 600 |
| install | 900 |
""", {}),
    ('piano-1', '2026-11-19 22:40', -300, 'amherst', ['piano', 'ideas'], [],
     'markdown', 'Left hand ostinato in fourths, right hand floats above.',
     {'attach': ['piano'], 'status': {'state': 'done'}}),
    ('piano-2', '2026-11-09 23:05', -300, 'amherst', ['piano'], ['ideas'],
     'markdown', """Same figure as last week but slower, almost a drone.

Try it on the organ setting.""", {}),
    ('piano-3', '2026-10-21 21:50', -240, 'amherst', ['piano', 'sugar_baby'],
     [], 'markdown', """Sugar Baby voicing: quartal stack on the IV chord
works better than the open fifth.""", {}),
    ('meeting', '2026-11-18 14:00', -300, 'amherst', ['teaching', 'meeting'],
     [], 'markdown', 'Curriculum meeting, recorded.',
     {'attach': ['meeting'], 'status': {'state': 'running'}}),
    ('class-plan', '2026-11-17 10:15', -300, 'amherst',
     ['teaching', 'sound_and_space'], [], 'markdown',
     """# sound and space, week 3

- listening walk around the quad
- reading: the soundscape chapter
- assignment: record one room three ways
""", {'source': 'remarkable'}),
    ('class-idea', '2026-11-02 16:30', -300, 'northampton',
     ['sound_and_space', 'ideas'], ['architecture'], 'markdown',
     'What if the final project is a room that tunes itself?', {}),
    ('class-reading', '2026-10-25 12:00', -240, 'amherst',
     ['sound_and_space', 'reading'], [], 'markdown',
     'Reading list draft. Need something on reverberation as history.',
     {}),
    ('synth', '2026-11-16 20:20', -300, 'easthampton', ['synth', 'studio'],
     ['music'], 'markdown',
     'Patched the sequencer into the filter CV. Very alive. Saved the patch '
     'notes in the binder.', {}),
    ('drawing', '2026-11-15 18:45', -300, 'amherst', ['home', 'drawing'], [],
     'markdown', 'A house with a very large sun.', {'attach': ['drawing']}),
    ('scan', '2026-11-14 09:30', -300, 'amherst', ['reading'], [],
     'markdown', 'Scanned page from the library book.',
     {'attach': ['scan'],
      'status': {'state': 'failed', 'step': 'ocr',
                 'error': 'vision model not loaded'}}),
    ('nyc-1', '2026-10-30 19:10', -240, 'new york', ['travel', 'music'],
     ['concert'], 'markdown',
     'Concert tonight. The low end in that room was something else.', {}),
    ('nyc-2', '2026-10-31 10:05', -240, 'new york', ['travel'], [],
     'markdown', 'Walked the High Line early. Wind noise everywhere.', {}),
    ('denver-1', '2026-11-24 08:50', -420, 'denver', ['travel', 'family'],
     [], 'markdown', 'Landed. Thinner air, everyone notices.', {}),
    ('denver-2', '2026-11-24 12:30', -420, 'denver', ['travel', 'ideas'],
     ['macrophones'], 'markdown',
     """Pressure readings at altitude would be a nice comparison for the
sensors. Bring one next time.""", {}),
    ('reading-1', '2026-11-08 21:00', -300, 'amherst', ['reading'], [],
     'markdown', 'Finished the book on listening. Mixed feelings.', {}),
    ('studio-1', '2026-11-06 15:45', -300, 'easthampton', ['studio'], [],
     'markdown', 'Cleared the bench. Found three power supplies.', {}),
    ('ideas-1', '2026-11-05 07:30', -300, 'amherst', ['ideas'], [],
     'markdown', 'A record that plays slower each time.',
     {'source': 'remarkable'}),
    ('music-1', '2026-11-04 22:10', -300, 'amherst', ['music', 'synth'], [],
     'markdown', 'Track sketch: 112 bpm, the hats are too busy.', {}),
    ('home-1', '2026-11-01 11:00', -240, 'amherst', ['home'], [], 'markdown',
     'Furnace making the noise again.', {}),
    ('teaching-1', '2026-10-29 14:30', -240, 'amherst', ['teaching'], [],
     'markdown', 'Office hours were busy. Everyone wants to talk about '
     'feedback loops.', {}),
    ('mac-early', '2026-10-15 16:00', -240, 'easthampton',
     ['macrophones', 'infrasound'], [], 'markdown',
     'First sensor arrived. Smaller than expected.', {}),
    ('infra-1', '2026-10-10 06:40', -240, 'amherst', ['infrasound'], [],
     'markdown', 'Storm front last night, should check the recordings.', {}),
    ('old-2022', '2022-03-14 10:22', -240, 'amherst', ['infrasound', 'ideas'],
     [], 'text', """infrasound from the dam, notes

# of sensors: 3
* spaced 50m apart
_maybe_ a fourth on the ridge

ask about access in april""", {}),
    ('old-2019', '2019-06-02 20:15', -240, 'northampton', ['music', 'piano'],
     [], 'text', """played the old upright at the church tonight
- the low C is out
- the pedal squeaks

still beautiful""", {}),
    ('old-2014', '2014-09-21 23:40', -240, 'amherst', ['ideas'], [], 'text',
     """sound as a way of knowing, not just a thing to know about.
write this down properly some day.
http://example.com/an-old-link""", {}),
]


def sine_wav(path, notes, rate=16000, seconds=0.6):
    length = int(rate * seconds)
    frames = b''.join(
        struct.pack('<h', int(9000 * math.sin(2 * math.pi * f * i / rate)
                              * min(1, (length - i) / 800)))
        for f in notes for i in range(length))
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)


def tiny_pdf(path, text):
    stream = f'BT /F1 18 Tf 72 720 Td ({text}) Tj ET'.encode()
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
        b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n%s\nendstream' % (len(stream), stream),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>',
    ]
    out, offsets = b'%PDF-1.4\n', []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n%s\nendobj\n' % (n, body)
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)
    out += b''.join(b'%010d 00000 n \n' % o for o in offsets)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (
        len(objects) + 1, xref)
    path.write_bytes(out)


DRAWING = """<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300">
<rect width="400" height="300" fill="#fffbe8"/>
<circle cx="300" cy="80" r="60" fill="#ffcc33" stroke="#e0a000" stroke-width="4"/>
<rect x="70" y="150" width="140" height="110" fill="#e85d4a" stroke="#333" stroke-width="3"/>
<polygon points="60,150 140,90 220,150" fill="#7a4a2a" stroke="#333" stroke-width="3"/>
<rect x="120" y="200" width="35" height="60" fill="#4a78c2"/>
<path d="M10 270 Q 200 250 390 275" stroke="#3a9a3a" stroke-width="8" fill="none"/>
</svg>"""

SCAN = """<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500">
<rect width="400" height="500" fill="#f4f1ea"/>
""" + ''.join(f'<rect x="40" y="{60 + 22 * i}" width="{300 - (i % 4) * 40}" '
              f'height="8" fill="#999"/>' for i in range(18)) + '</svg>'


def make_files(root):
    sine_wav(root / 'piano-idea.wav', [196, 262, 349, 466, 349, 262])
    sine_wav(root / 'meeting.wav', [220, 220, 247, 220], seconds=1.5)
    tiny_pdf(root / 'guidelines.pdf', 'Grant guidelines (fake)')
    (root / 'drawing.svg').write_text(DRAWING)
    (root / 'scan.svg').write_text(SCAN)
    return {
        'piano': ('piano-idea.wav', 'audio/wav', None),
        'meeting': ('meeting.wav', 'audio/wav', None),
        'guidelines': ('guidelines.pdf', 'application/pdf',
                       'Grant guidelines (fake). Eligibility, budget limits, '
                       'and deadlines.'),
        'drawing': ('drawing.svg', 'image/svg+xml', None),
        'scan': ('scan.svg', 'image/svg+xml', None),
    }


def to_utc(stamp, offset):
    local = datetime.strptime(stamp, '%Y-%m-%d %H:%M')
    return (local - timedelta(minutes=offset)).replace(tzinfo=timezone.utc)


def build():
    root = Path(tempfile.mkdtemp(prefix='repa-stub-'))
    files = make_files(root)
    places = {p['name']: p for p in PLACES}
    ids = {key: f'{int(to_utc(stamp, offset).timestamp()):08x}{n:016x}'
           for n, (key, stamp, offset, *_) in enumerate(ENTRIES)}
    entries, attachments = [], []
    for row in ENTRIES:
        key, stamp, offset, place, manual, auto, fmt, content, extra = row
        when = to_utc(stamp, offset).isoformat(timespec='seconds')
        content = content.format(**ids) if '{' in content else content
        history = extra.get('versions', []) + [content]
        attached = []
        for n, name in enumerate(extra.get('attach', [])):
            filename, content_type, transcript = files[name]
            a_id = f'{ids[key][:8]}a{n:015x}'
            attachments.append({
                'id': a_id, 'entry': ids[key],
                'kind': next((k for k in ('image', 'audio')
                              if content_type.startswith(k)), 'pdf'),
                'filename': filename, 'content_type': content_type,
                'path': str(root / filename), 'transcript': transcript,
            })
            attached.append(a_id)
        entries.append({
            'id': ids[key],
            'time': when,
            'offset': offset,
            'content': content,
            'format': fmt,
            'tags': ([{'name': t, 'auto': False} for t in manual]
                     + [{'name': t, 'auto': True} for t in auto]),
            'location': {k: places[place][k] for k in ('lat', 'lon')},
            'place': place,
            'pinned': when if extra.get('pinned') else None,
            'version': len(history),
            'versions': [{'version': n, 'content': c,
                          'time': (to_utc(stamp, offset) - timedelta(
                              hours=20 * (len(history) - n))).isoformat(
                              timespec='seconds')}
                         for n, c in enumerate(history, 1)],
            'status': extra.get('status', {'state': 'done'}),
            'attachments': attached,
            'deleted': None,
            'source': extra.get('source', 'desktop'),
        })
    return entries, attachments, PLACES, root
