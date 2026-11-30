# Backup and restore

Business and customer data lives in PostgreSQL (Neon in the pilot) and product
photos live in media storage (Cloudinary in the pilot). **No business data,
database dump, customer list or credential is ever committed to GitHub.** The
repository's `.gitignore` excludes `backups/` and `*.dump`.

## 1. Neon point-in-time restore (first line of defence)

Neon keeps a history of the database (the free plan keeps a short window, check
the current limit in the Neon console). To recover from a bad change:

1. Neon console → your project → **Branches** → **Create branch**.
2. Choose **From a point in time** and pick a time just before the problem.
3. Open the new branch, copy its connection string, and check the data
   (for example with `psql` or by pointing a local API at it).
4. When satisfied, either make it the primary branch in Neon, or set the API's
   `DATABASE_URL` (Render → Environment) to the new branch's URL and redeploy.

Never delete the original branch until the restored data has been checked.

## 2. Manual backups with `pg_dump` (copy you own)

Run from the repository root on your own machine (needs the PostgreSQL client
tools, same major version as the server or newer):

```bash
DATABASE_URL='postgresql://<user>:<password>@<host>/<db>?sslmode=require' scripts/backup-db.sh
```

This writes `backups/handlooms-YYYYmmdd-HHMMSS.dump` (custom format, compressed,
readable only by you) and checks the archive can be read. Suggested routine:
weekly during the pilot and before every migration or bulk import. Keep copies on
your own machine or private cloud drive; delete old ones you no longer need.

Use the direct (non-pooled) Neon connection string for `pg_dump`.

## 3. Restoring a dump

Restore into a **new, empty** database first, never straight over the live one:

```bash
# Create the target, e.g. a new Neon branch/database, or locally:  createdb handlooms_restore
DATABASE_URL='postgresql://<user>:<password>@<host>/handlooms_restore?sslmode=require' \
  scripts/restore-db.sh backups/handlooms-20261130-120000.dump
```

The script refuses to restore into a database that already has tables. Only if
you really mean to replace an existing database, add `--force` (objects in the
dump are dropped and recreated). After restoring, check the data, run
`alembic upgrade head` from `backend/` if the code is newer than the dump, and
then point `DATABASE_URL` at the restored database.

## 4. Media (photos)

Cloudinary keeps the uploaded assets; deleting a product deletes its photos. To
keep an offline copy of photos, use Cloudinary's backup feature (paid plans) or
download assets from the Media Library. A database restored to an earlier time
may reference photos deleted since: those show as missing images and can be
re-uploaded. Leftover files that no row references are listed by:

```bash
cd backend && python -m app.maintenance orphans            # dry run
cd backend && python -m app.maintenance orphans --delete   # asks for confirmation
```

Do not run orphan cleanup right after restoring an older database backup: files
that only the newer data referenced would be reported as orphans. Restore first,
point the API at the final database, then clean up.
