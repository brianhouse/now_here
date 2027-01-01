import sys
from pathlib import Path

import requests
import yaml

import pdf
import photo
import transcribe

STEPS = {'photo': photo, 'pdf': pdf, 'transcribe': transcribe}

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
API = config['api']

api = requests.Session()
api.headers['Authorization'] = f"Bearer {config['token']}"


class Stale(Exception):
    pass


def call(method, path, **options):
    r = api.request(method, f'{API}{path}', **options)
    if r.status_code == 409:
        raise Stale
    r.raise_for_status()
    return r


def unprocessed(**params):
    while items := call('GET', '/unprocessed', params=params).json()['items']:
        # an entry that is already running may have crashed the last run
        yield from sorted(items, key=lambda entry:
                          entry['status']['state'] == 'running')


def send(entry, **results):
    call('PATCH', f"/entries/{entry['id']}/derived",
         json={'stamp': entry['stamp'], **results})


def is_done(step, attachment):
    return attachment['metadata_done' if step is photo else 'text_done']


def save(step, entry, attachment, result):
    if step is photo:
        send(entry, attachments={attachment['id']: result})
    else:
        call('PUT', f"/attachments/{attachment['id']}/text",
             json={'model': step.MODEL, **result})


def run(name, entry, redo):
    step = STEPS[name]
    files = [a for a in entry['attachments'] if step.wants(entry, a)]
    todo = [a for a in files if redo or not is_done(step, a)]
    for attachment in todo:
        data = call('GET', f"/attachments/{attachment['id']}").content
        save(step, entry, attachment, step.read(data))
    ran_before = name in [past['step'] for past in entry['steps']]
    if todo or redo or not ran_before:
        send(entry, steps=[{'step': name,
                            'model': step.MODEL if files else None}])


def attempt(entry, names, redo):
    for name in names:
        send(entry, status={'state': 'running', 'step': name})
        try:
            run(name, entry, redo)
        except (Stale, requests.ConnectionError):
            raise
        except Exception as e:
            print(f"{entry['id']} failed: {name}: {e!r}")
            return send(entry, status={'state': 'failed', 'step': name,
                                       'error': repr(e)})
    send(entry, status={'state': 'done'})
    print(f"{entry['id']} done: {', '.join(names)}")


def process(entry, names, redo=False):
    try:
        attempt(entry, names, redo)
    except Stale:
        print(f"{entry['id']} changed meanwhile, left for the next run")


def main():
    for entry in unprocessed():
        process(entry, STEPS)
    for name, step in STEPS.items():
        for entry in unprocessed(step=name, model=step.MODEL):
            process(entry, [name], redo=True)


if __name__ == '__main__':
    try:
        main()
    except requests.ConnectionError:
        sys.exit('API not reachable')
