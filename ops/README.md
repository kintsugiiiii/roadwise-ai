# PostgreSQL operations

Apply migrations from the backend directory with the backend Python environment active:

```bash
cd backend
alembic upgrade head
```

With `DATABASE_URL` set in your environment, run these commands from the repository root:

```bash
BACKUP_DIR=./backups ./ops/backup-postgres.sh
BACKUP_FILE=./backups/roadwise-example.dump ./ops/restore-postgres.sh
```

Restore into a dedicated database when testing backups.
