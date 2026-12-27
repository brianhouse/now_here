import os
import subprocess
import sys
from datetime import date
from hashlib import sha256
from pathlib import Path

import yaml
from pymongo import MongoClient

from db import config
from files import ORIGINALS, ROOT, original

REPO = Path(__file__).resolve().parent.parent
BACKUPS = REPO / 'data' / 'backup'
KEEP = 30
MONGOD = ['docker', 'compose', '-f', REPO / 'compose.yaml', 'exec', '-T',
          'mongod']
RESTORE = ['mongorestore', '--quiet', '--archive', '--gzip', '--oplogReplay',
           '--stopOnError']
SCRATCH = 'somewhere-restore-test'
SCRATCH_PORT = 27019
RESET_PASSWORD = '''
db.getSiblingDB('admin').updateUser('mongot', {
  pwd: fs.readFileSync('/data/configdb/mongot', 'utf8')
})
'''


def run(*command, **options):
    return subprocess.run(command, check=True, **options)


def dump():
    BACKUPS.mkdir(parents=True, exist_ok=True)
    path = BACKUPS / f'{date.today()}.archive.gz'
    partial = path.with_suffix('.partial')
    with partial.open('wb') as f:
        run(*MONGOD, 'mongodump', '--quiet', '--oplog', '--archive', '--gzip',
            stdout=f)
    partial.replace(path)
    for old in sorted(BACKUPS.glob('*.archive.gz'))[:-KEEP]:
        old.unlink()
    print(f'{path.name}: {path.stat().st_size:,} bytes')


def offsite(settings):
    env = os.environ | {'RESTIC_REPOSITORY': settings['repository'],
                        'RESTIC_PASSWORD': settings['password']}
    run('restic', 'backup', '--quiet', BACKUPS, ROOT, env=env)
    run('restic', 'forget', '--quiet', '--prune', '--keep-daily', '30',
        '--keep-weekly', '12', '--keep-monthly', 'unlimited', env=env)
    print('sent offsite')


def problems(db):
    for entry in db.entries.find():
        versions = db.versions.count_documents({'entry': entry['_id']})
        if versions != entry['version']:
            yield f"{entry['_id']}: {versions} of {entry['version']} versions"
        for a in entry['attachments'] + entry.get('removed', []):
            path = original(a)
            if not path.exists():
                yield f'{path.name}: missing'
            elif sha256(path.read_bytes()).hexdigest() != a['sha256']:
                yield f'{path.name}: damaged'


def test():
    path = max(BACKUPS.glob('*.archive.gz'))
    compose = yaml.safe_load((REPO / 'compose.yaml').read_text())
    run('docker', 'run', '--rm', '--detach', '--name', SCRATCH, '--publish',
        f'127.0.0.1:{SCRATCH_PORT}:27017',
        compose['services']['mongod']['image'], stdout=subprocess.DEVNULL)
    try:
        client = MongoClient(port=SCRATCH_PORT)
        client.admin.command('ping')
        with path.open('rb') as f:
            run('docker', 'exec', '-i', SCRATCH, *RESTORE, stdin=f)
        db = client[config['mongo']['database']]
        found = list(problems(db))
        print(f'{path.name}: {db.entries.count_documents({})} entries, '
              f'{db.versions.count_documents({})} versions, '
              f'{len(list(ORIGINALS.glob("*")))} files')
    finally:
        run('docker', 'kill', SCRATCH, stdout=subprocess.DEVNULL)
    if found:
        sys.exit('\n'.join(found))
    print('restore test passed')


def restore(path):
    db = MongoClient(config['mongo']['uri'])[config['mongo']['database']]
    if db.entries.count_documents({}):
        sys.exit('the database already has entries; nothing restored')
    with open(path, 'rb') as f:
        run(*MONGOD, *RESTORE, '--drop', stdin=f)
    run(*MONGOD, 'mongosh', '--quiet', '--eval', RESET_PASSWORD,
        stdout=subprocess.DEVNULL)
    print(f'{db.entries.count_documents({})} entries restored')


if __name__ == '__main__':
    match sys.argv[1:]:
        case []:
            dump()
            settings = config.get('restic') or {}
            if settings.get('repository'):
                offsite(settings)
        case ['test']:
            test()
        case ['restore', path]:
            restore(path)
        case _:
            sys.exit('usage: backup.py [test | restore FILE]')
