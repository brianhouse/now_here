# Backups

`core/backup.py` backs up the new system in three places:

- `data/backup`: one database file per day, the newest 30
- Time Machine: `data/backup`, plus the photos, PDFs, and audio in `data/files`
- S3: an encrypted copy of both folders, made with [restic](https://restic.net)

`backup.sh`, `restore.sh`, and `upload.py` in this folder belong to the old system, which runs its own copies from `~/Studio/now_here`. Don't use them for the new one.

## Run and test

The containers must be running. From `core/`:

```
venv/bin/python backup.py
venv/bin/python backup.py test
```

- The first command saves the database, then sends the copy to S3. It should end with `sent offsite`. A second run on the same day replaces that day's file.
- The second command restores the newest local file into a temporary database, checks every version and attached file, and deletes the temporary database. It doesn't test the S3 copy.

## Set up S3 (once)

**1. AWS keys.** restic reads them from `~/.aws/credentials`. If that file doesn't exist, create an access key in the AWS console (IAM > Users > your user > Security credentials), then run:

```
brew install awscli
aws configure
```

**2. Bucket rules.** The bucket must not delete old files or move them to Glacier, because that breaks the copy.

```
aws s3api get-bucket-lifecycle-configuration --bucket brian-house-archive
aws s3api get-bucket-versioning --bucket brian-house-archive
```

On 2026-12-26, the only rule moved files to Standard-IA after 30 days. That is safe: restic can still read them right away, but a full restore costs a small fee per GB. Versioning printed nothing, so it is off. If it is ever on, S3 keeps the data that restic deletes, and you pay for it.

**3. restic.**

```
brew install restic
restic -r s3:s3.amazonaws.com/brian-house-archive/repa init
```

`init` asks for a new password. Save it in your password manager and on paper. Without it, nobody can open the copy.

**4. Settings.** Add this to `core/config.yaml`, with that password:

```
restic:
  repository: s3:s3.amazonaws.com/brian-house-archive/repa
  password: PASSWORD
```

S3 keeps 30 daily copies, 12 weekly copies, and every monthly copy. To list them:

```
restic -r s3:s3.amazonaws.com/brian-house-archive/repa snapshots
```

## Schedule

Run `crontab -e` and add this line, which is also in `crontab.smp`:

```
40 */4 * * * cd /Users/house/Studio/repa/core && PATH=/usr/local/bin:/opt/homebrew/bin:$HOME/.orbstack/bin:$PATH venv/bin/python backup.py >> ../data/backup/backup.log 2>&1
```

- It runs every 4 hours, after the email, Notes, reMarkable, and Voice Memos jobs, so that new entries get a backup right away. Cron skips a run if the Mac is asleep, and the run fails if the containers are down.
- Nothing alerts you when a backup fails. Look for `sent offsite` in `data/backup/backup.log`.

## Restore on a new or empty system

1. Follow "Set up (once)" in the [main README](../README.md), but skip `tokens.py`, because the backup contains your tokens.
2. Copy `data/files` and `data/backup` from Time Machine into `data/`. To get them from S3 instead, set up the AWS keys, install restic, and run this command. Both folders are then inside `~/Desktop/restored`.

   ```
   restic -r s3:s3.amazonaws.com/brian-house-archive/repa restore latest --target ~/Desktop/restored
   ```

3. From `core/`, with the date of the newest file:

   ```
   venv/bin/python backup.py restore ../data/backup/2026-12-31.repa.gz
   ```

It stops without a change if the database already has entries.

Backups from before the move to the database name `repa` (2026-12-31) hold a database called `somewhere`. To restore one, first set `database: somewhere` in `core/config.yaml`. `backup.py test` needs the same setting for them, or it finds 0 entries and still passes.
