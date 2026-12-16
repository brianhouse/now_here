import base64
import json
import mimetypes
import re
import subprocess
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

import requests
import yaml

FOLDER = 'Notes'
DAYS = 14
BLOCKS = {'div', 'p', 'li', 'ul', 'ol', 'h1', 'h2', 'h3', 'tr'}
DATA_URI = re.compile(r'data:([\w/+.-]+);base64,(.+)', re.S)
LIST = '''
function run([folder, days]) {
  const cutoff = new Date(Date.now() - days * 864e5)
  return JSON.stringify(Application('Notes').folders.byName(folder).notes()
    .filter(n => n.creationDate() < cutoff)
    .map(n => ({id: n.id(), title: n.name(), body: n.body(),
                created: Math.floor(n.creationDate() / 1000),
                attachments: n.attachments().length})))
}
'''
DELETE = '''
function run([id]) {
  Application('Notes').notes.byId(id).delete()
}
'''

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
API = config.get('api') or 'http://localhost:8765/api'

api = requests.Session()
api.headers['Authorization'] = f"Bearer {config.get('token') or ''}"


class Body(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.text, self.images = [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        src = dict(attrs).get('src') or ''
        if tag == 'br':
            self.text.append('\n')
        elif tag == 'li':
            self.text.append('- ')
        elif tag == 'img' and (match := DATA_URI.match(src)):
            self.images.append((match[1], base64.b64decode(match[2])))

    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self.text.append('\n')

    def handle_data(self, data):
        self.text.append(data.replace('\n', ''))


def osascript(script, *args):
    return subprocess.run(['osascript', '-l', 'JavaScript', '-e', script,
                           *args], capture_output=True, text=True,
                          check=True).stdout


def read(note):
    body = Body(note['body'])
    text = re.sub(r'\n{3,}', '\n\n', ''.join(body.text)).strip()
    return text.removeprefix(note['title']).strip(), body.images


def post(note, content, images):
    when = datetime.fromtimestamp(note['created'], timezone.utc)
    offset = when.astimezone().utcoffset().total_seconds() // 60
    r = api.post(f'{API}/entries', json={
        'content': content, 'tags': note['title'].split(),
        'time': when.isoformat(), 'offset': int(offset),
        'source': 'notes', 'source_id': note['id']})
    r.raise_for_status()
    entry = r.json()
    if images and not entry['attachments']:
        api.post(f"{API}/entries/{entry['id']}/attachments", files=[
            ('files', (f'image-{i}{mimetypes.guess_extension(kind) or ""}',
                       data, kind))
            for i, (kind, data) in enumerate(images, 1)
        ]).raise_for_status()
    print(f"{when.isoformat()} {note['id']} -> {entry['id']}")


def main():
    dry_run = '--dry-run' in sys.argv
    for note in json.loads(osascript(LIST, FOLDER, str(DAYS))):
        if note['title'] == 'New Note' or note['title'].startswith('PIN'):
            continue
        content, images = read(note)
        keep = len(images) < note['attachments']
        if dry_run:
            print(f"{note['id']}: {len(content)} characters, "
                  f"{len(images)} of {note['attachments']} attachments, "
                  f"{'keep' if keep else 'delete'}")
            continue
        try:
            post(note, content, images)
        except Exception as e:
            print(f"failed: {note['id']}: {e!r}")
        else:
            if keep:
                print(f"kept: {note['id']} has attachments that are not "
                      "inline images")
            else:
                osascript(DELETE, note['id'])


if __name__ == '__main__':
    main()
