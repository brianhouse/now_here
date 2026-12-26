# now/here

A personal journal and notes system, in the middle of a rebuild. This branch holds the new version. The old one still runs from its own folder, `~/Studio/now_here`.

- `core/`: the API and its database settings ([details](core/README.md))
- `interfaces/`: the desktop app, and the email, Notes, and reMarkable importers
- `stub/`: a fake API with invented entries, which the interfaces use until the core is finished ([how to run it](stub/README.md))
- `API.md` lists the endpoints, and `CLAUDE.md` holds the decisions and the build order

## Set up (once)

You need OrbStack, running, and Python 3.10 or newer. From this folder:

```
docker compose up -d --wait
cd core
cp config.yaml.smp config.yaml
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python tokens.py create desktop write
```

The last command prints a token once. Save it in your password manager.

Then leave the live database files out of Time Machine. From this folder:

```
tmutil addexclusion data/mongo data/mongot
```

## Start and stop

`compose.yaml` describes the two database containers: `mongod` (the database, on port 27018) and `mongot` (search). Only this Mac can reach them. From this folder:

```
docker compose up -d --wait
docker compose ps
docker compose down
```

These start the containers, show whether they run, and stop them. The containers also start again with OrbStack, unless you stopped them with `down`.

The API is separate. Start it in its own terminal, and stop it with Ctrl+C:

```
cd core
venv/bin/uvicorn server:app --port 8766
```

After you pull or change code, restart the API. If `requirements.txt` changed, run `venv/bin/pip install -r requirements.txt` first.

## Tokens

Every client needs its own token. From `core/`:

```
venv/bin/python tokens.py create email capture
venv/bin/python tokens.py list
venv/bin/python tokens.py revoke email
```

The scopes are `read`, `capture` (add entries only), `process` (for workers), and `write` (everything). If you lose a token, revoke it and create it again.

## Don't lose your data

- Every entry is in `data/`, which git ignores. Never delete that folder, and never run `git clean -fdx` here.
- There is no backup of the new database yet. Don't keep anything in it that you can't lose.
- A copy of `data/mongo` isn't a safe backup while the containers run.
