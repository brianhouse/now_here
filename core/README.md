# now/here core

The real API that replaces `stub/`. So far it handles entries: create, read, edit, history, trash, and changes. Attachments, lists, search, pins, tags, and places come next, so the desktop app and the interfaces still use the stub.

## Set up

Needs OrbStack (or Docker) and Python 3.10 or newer. From the repo root:

```
docker compose up -d --wait
cd core
cp config.yaml.smp config.yaml
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

- `mongod` listens on `localhost:27018`, only on this machine
- `mongot` handles search and is reachable only from `mongod`
- On the first start, `mongo/init.js` makes a random password for `mongot` and stores it in `data/keys`, so there is no secret to create or commit
- The databases have no login of their own. Any program on this machine can connect, as with the old system.
- Data lives in `data/mongo` and `data/mongot`, which git ignores. `docker compose down` keeps it. Deleting `data/`, or running `git clean -fdx`, deletes every entry.
- Run `docker compose down` before you move or copy `data/mongo`. For backups, use `mongodump`, not a copy of the live files.

## Tokens

```
venv/bin/python tokens.py create desktop write
venv/bin/python tokens.py create email capture
venv/bin/python tokens.py list
venv/bin/python tokens.py revoke email
```

- The token is printed once. Only its hash is stored.
- Scopes: `read`, `capture`, `process`, and `write`. A token can hold more than one.

## Run

```
venv/bin/uvicorn server:app --port 8766
```

Save an entry and read it back. In zsh, the first line asks for the token without showing it:

```
read -s "TOKEN?token: "
curl -s localhost:8766/api/entries -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"source": "desktop", "content": "hello", "tags": ["test"]}'
curl -s localhost:8766/api/changes -H "Authorization: Bearer $TOKEN"
```

- `POST /entries` returns `201` for a new entry, and `200` with the existing one if its `id` or `source_id` is already there
- A token with only `capture` gets back just the `id` and `attachments`, so it can't be used to read entries
- `GET /changes` returns the latest state of each changed entry and a `counter`. Send that back as `since`, and repeat until `items` is empty

## Files

- `../compose.yaml`: the two containers
- `mongo/`: their settings
- `db.py`: the database connection and indexes
- `tokens.py`: creates, lists, and revokes tokens
- `server.py`: routes, scopes, and input checks
- `store.py`: reads and writes entries. Every write goes through `save`, which raises the change counter in the same transaction
- `text.py`: links, previews, version diffs, and merging
