# now/here core

The real API that replaces `stub/`. So far it handles entries (create, read, edit, history, trash, and changes), attachments, lists, streams, keyword search, pins, tags, places, and the routes for the worker. `backup.py` backs it up. The worker itself is a separate program, in [worker/](../worker/README.md).

Setup, running, and tokens are in the [main README](../README.md).

## Database

- `mongod` listens on `localhost:27018`, only on this machine
- `mongot` handles search and is reachable only from `mongod`
- On the first start, `mongo/init.js` makes a random password for `mongot` and stores it in `data/keys`, so there is no secret to create or commit
- The databases have no login of their own. Any program on this machine can connect, as with the old system.
- Run `docker compose down` before you move or copy `data/mongo`. For backups, use `backup.py`, not a copy of the live files.
- Only the hash of each token is stored. A token can hold more than one scope.

## Test it

Save an entry and read it back. In zsh, the first line asks for the token without showing it:

```
read -s "TOKEN?token: "
curl -s localhost:8766/api/entries -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"source": "desktop", "content": "hello", "tags": ["test"]}'
curl -s localhost:8766/api/changes -H "Authorization: Bearer $TOKEN"
```

Attach a file to an entry, with the `id` from the first reply:

```
curl -s localhost:8766/api/entries/ID/attachments -H "Authorization: Bearer $TOKEN" -F files=@photo.jpg
```

- `POST /entries` returns `201` for a new entry, and `200` with the existing one if its `id` or `source_id` is already there
- A token with only `capture` gets back just the `id` and `attachments`, so it can't be used to read entries
- `GET /changes` returns the latest state of each changed entry and a `counter`. Send that back as `since`, and repeat until `items` is empty

## Worker routes

- Every entry has a `stamp`, which changes when its text or attachments change. The worker sends the stamp back with its results, and the API refuses results for an old one, so they can't land on newer text.
- `SETTLE` in `store.py` is how long an entry must be left alone before the worker gets it (one minute)
- Create the worker's token with `venv/bin/python tokens.py create worker read process`
- The routes are in [API.md](../API.md)

## Files

- `../compose.yaml`: the two containers
- `mongo/`: their settings
- `db.py`: the database connection and indexes
- `tokens.py`: creates, lists, and revokes tokens
- `server.py`: routes, scopes, and input checks
- `store.py`: reads and writes entries. Every write goes through `save`, which raises the change counter in the same transaction
- `files.py`: saves uploads in `data/files` and makes thumbnails
- `backup.py`: dumps the database, tests a restore, and restores. It uses `mongodump --oplog`, so writes during a dump can't leave it inconsistent
- `lists.py`: recents, search, streams, pins, tags, and places. `RARE_SHARE` and `AUTO_FACTOR` tune which entries join a stream
- `text.py`: links, previews, version diffs, and merging
