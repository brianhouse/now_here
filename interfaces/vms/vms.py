import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

RECORDINGS = Path.home() / ('Library/Group Containers/'
                            'group.com.apple.VoiceMemos.shared/Recordings')
EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
SETTLE = 3600
MIN_BYTES_PER_SECOND = 1000
TYPES = {'.m4a': 'audio/mp4', '.qta': 'audio/quicktime'}
QUERY = '''
SELECT ZUNIQUEID AS id, ZENCRYPTEDTITLE AS title, ZPATH AS path,
       ZDATE AS created, ZDURATION AS duration
FROM ZCLOUDRECORDING WHERE ZEVICTIONDATE IS NULL ORDER BY ZDATE
'''

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
API = config['api']
SINCE = config.get('since') or date.min

api = requests.Session()
api.headers['Authorization'] = f"Bearer {config['token']}"


def read_memos():
    uri = f"{(RECORDINGS / 'CloudRecordings.db').as_uri()}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    for row in db.execute(QUERY).fetchall():
        when = (EPOCH + timedelta(seconds=row['created'])).astimezone()
        if when.date() >= SINCE:
            yield {**row, 'when': when,
                   'path': RECORDINGS / (row['path'] or '')}


def skip_reason(memo):
    if not memo['path'].is_file():
        return 'not downloaded'
    stat = memo['path'].stat()
    if stat.st_size < memo['duration'] * MIN_BYTES_PER_SECOND:
        return 'not fully downloaded'
    if stat.st_mtime > time.time() - SETTLE:
        return 'changed in the last hour'


def post(memo):
    path, when = memo['path'], memo['when']
    title = (memo['title'] or path.stem).replace('/', '-')
    r = api.post(f'{API}/entries', json={
        'time': when.isoformat(timespec='seconds'),
        'offset': int(when.utcoffset().total_seconds() // 60),
        'source': 'vms', 'source_id': memo['id']})
    r.raise_for_status()
    entry = r.json()
    if not entry['attachments']:
        with path.open('rb') as audio:
            api.post(f"{API}/entries/{entry['id']}/attachments",
                     files={'files': (f'{title}{path.suffix}', audio,
                                      TYPES.get(path.suffix))}
                     ).raise_for_status()
        print(f"{when.isoformat()} {memo['id']} -> {entry['id']}")


def main():
    dry_run = '--dry-run' in sys.argv
    for memo in read_memos():
        reason = skip_reason(memo)
        if dry_run or reason:
            print(f"{memo['when']:%Y-%m-%d %H:%M} {memo['id']} "
                  f"{memo['path'].suffix} {memo['duration']:.0f}s: "
                  f"{f'skip, {reason}' if reason else 'upload'}")
            continue
        try:
            post(memo)
        except Exception as e:
            print(f"failed: {memo['id']}: {e!r}")


if __name__ == '__main__':
    main()
