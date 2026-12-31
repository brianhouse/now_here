# now/here

A personal journal and notes system, in the middle of a rebuild. This branch holds the new version. The old one still runs from its own folder, `~/Studio/now_here`.

- `core/`: the API and its database settings ([details](core/README.md))
- `interfaces/`: the desktop app, and the email, Notes, and reMarkable importers
- `worker/`: transcribes recordings and reads the text in PDFs ([details](worker/README.md))
- `stub/`: a fake API with invented entries, for trying the interfaces without real data ([how to run it](stub/README.md))
- `backup/`: how backups work ([details](backup/README.md)), plus the old system's scripts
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

### Start the API at boot

`crontab.smp` has a line that starts the API when the Mac boots, and starts it again if it stops. It needs the containers, so turn on "Start at login" in the settings of OrbStack. Until the containers are ready, the line keeps trying. Its log is `data/api.log`.

With that line in your crontab, don't start the API by hand. To restart it, for example after a code change:

```
kill $(lsof -ti tcp:8766 -s tcp:listen)
```

To stop it until the next boot:

```
pkill -f 'uvicorn server:app'
```

### After a code change

Restart the API. If `requirements.txt` changed, run `venv/bin/pip install -r requirements.txt` first.

## Tokens

Every client needs its own token. From `core/`:

```
venv/bin/python tokens.py create email capture
venv/bin/python tokens.py list
venv/bin/python tokens.py revoke email
```

The scopes are `read`, `capture` (add entries only), `process` (for workers), and `write` (everything). If you lose a token, revoke it and create it again.

## Back up

From `core/`:

```
venv/bin/python backup.py
venv/bin/python backup.py test
```

The first command saves the database and sends an encrypted copy to S3. The second proves that the newest backup can be restored. [backup/README.md](backup/README.md) covers the S3 setup, the schedule, and how to restore.

## Don't lose your data

- Every entry is in `data/`, which git ignores. Never delete that folder, and never run `git clean -fdx` here.
- The database is only as safe as your last backup. Run one before you change anything big.
- A copy of `data/mongo` isn't a safe backup while the containers run.
