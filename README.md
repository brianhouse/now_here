# repa

repa /ˈreːpa/ (Swedish)

1. To scratch, to leave a visible mark.
2. To strip seeds or leaves from a stalk by hand.
3. (casual) To rehearse. Short for repetera.

Phrases
repa mod: to pluck up courage
repa sig: to recover, to get back on one's feet
repa upp: to unravel

Origin: common with riva, "to tear”; repa mod and repa sig from "to gather"

A personal second-brain system.


## Structure

- `core/`: the API and its database settings ([details](core/README.md))
- `interfaces/`: the [desktop app](interfaces/desktop/README.md), and the importers for [email](interfaces/email/README.md), [Notes](interfaces/notes/README.md), [reMarkable](interfaces/remarkable/README.md), and [Voice Memos](interfaces/vms/README.md)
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

Double-click `start.command` to start or restart the API and the desktop app. It also starts OrbStack and the containers if they aren't running. To stop the API and the desktop app, press Ctrl+C or close the window. It doesn't start the worker.

To do it by hand:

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

### Start everything at boot

`crontab.smp` has the lines for the whole system:

- When the Mac boots, they start the API, the desktop app, and the worker, and start each one again if it stops. The logs are `data/api.log`, `data/desktop.log`, and `data/worker.log`.
- The importers run two minutes after the Mac boots, and then every 4 hours. The backup runs every 4 hours.

The API needs the containers, so turn on "Start at login" in the settings of OrbStack. Until the containers are ready, the API line keeps trying.

With these lines in your crontab, don't start the API, the desktop app, or the worker by hand. To restart the API, for example after a code change:

```
kill $(lsof -ti tcp:8766 -s tcp:listen)
```

For the desktop app, use port 8767. Or double-click `start.command`, which restarts both.

To stop the API until the next boot:

```
pkill -f 'uvicorn server:app --port 8766'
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
