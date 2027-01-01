import io
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import paramiko
import requests
import yaml
from pypdf import PdfReader, PdfWriter

HOST = '10.11.99.1'
XOCHITL = '/home/root/.local/share/remarkable/xochitl'
NOTEBOOK = 'Quick sheets'
SETTLE = 3600
ZONE = ZoneInfo('America/New_York')

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
API = config.get('api') or 'http://localhost:8765/api'
PASSWORD = (config.get('remarkable') or {}).get('password')

api = requests.Session()
api.headers['Authorization'] = f"Bearer {config.get('token') or ''}"


def run(ssh, command):
    return ssh.exec_command(command)[1].read().decode()


def find_notebook(ssh):
    found = run(ssh, f'grep -l "{NOTEBOOK}" {XOCHITL}/*.metadata'
                     ' | xargs -r grep -L "trash"').split()
    if not found:
        sys.exit(f'{NOTEBOOK} not found')
    return Path(found[0]).stem


def read_pages(ssh, uuid):
    content = json.loads(run(ssh, f'cat {XOCHITL}/{uuid}.content'))
    ids = [p['id'] for p in content['cPages']['pages'] if 'deleted' not in p]
    tags = {}
    for tag in content.get('pageTags') or []:
        tags.setdefault(tag['pageId'], []).append(tag['name'])
    stats = run(ssh, f'cd {XOCHITL}/{uuid} && stat -c "%n %Y" *.rm')
    mtimes = {name.removesuffix('.rm'): int(t)
              for name, t in map(str.split, stats.splitlines())}
    return ids, tags, mtimes


def group_pages(ids, tags, mtimes):
    groups = []
    for index, page_id in enumerate(ids):
        if page_id not in mtimes:
            continue
        page = {'index': index, 'mtime': mtimes[page_id]}
        if 'cont' in tags.get(page_id, []) and groups:
            groups[-1]['pages'].append(page)
        else:
            groups.append({'id': page_id, 'tags': tags.get(page_id, []),
                           'pages': [page]})
    return groups


def capture_time(mtime):
    when = datetime.fromtimestamp(mtime, ZONE)
    offset = when.utcoffset().total_seconds() // 60
    return when.isoformat(timespec='seconds'), int(offset)


def post(group, pdf):
    writer = PdfWriter()
    for page in group['pages']:
        writer.add_page(pdf.pages[page['index']])
    data = io.BytesIO()
    writer.write(data)
    when, offset = capture_time(group['pages'][0]['mtime'])
    r = api.post(f'{API}/entries', json={
        'tags': group['tags'], 'time': when, 'offset': offset,
        'source': 'remarkable', 'source_id': group['id']})
    r.raise_for_status()
    entry = r.json()
    if not entry['attachments']:
        api.post(f"{API}/entries/{entry['id']}/attachments",
                 files={'files': (f"{group['id']}.pdf", data.getvalue(),
                                  'application/pdf')}).raise_for_status()
        print(f"{when} {group['id']} -> {entry['id']}")


def main():
    with paramiko.SSHClient() as ssh:
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            ssh.connect(HOST, username='root', timeout=10,
                        password=PASSWORD)
        except OSError:
            sys.exit('reMarkable not connected')
        uuid = find_notebook(ssh)
        ids, tags, mtimes = read_pages(ssh, uuid)
    r = requests.get(f'http://{HOST}/download/{uuid}/pdf', timeout=300)
    r.raise_for_status()
    pdf = PdfReader(io.BytesIO(r.content))
    if len(pdf.pages) != len(ids):
        sys.exit(f'PDF has {len(pdf.pages)} pages, notebook has {len(ids)}')
    settled = time.time() - SETTLE
    for group in group_pages(ids, tags, mtimes):
        if max(p['mtime'] for p in group['pages']) < settled:
            post(group, pdf)


if __name__ == '__main__':
    main()
