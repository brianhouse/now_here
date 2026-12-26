# now/here core

The real API that replaces `stub/`. So far it has the database and the access tokens. The API itself is not built yet.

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

## Files

- `../compose.yaml`: the two containers
- `mongo/`: their settings
- `db.py`: the database connection and indexes
- `tokens.py`: creates, lists, and revokes tokens
