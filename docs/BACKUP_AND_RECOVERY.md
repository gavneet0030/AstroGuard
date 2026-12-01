# Backup and Recovery

## SQLite

SQLite is for local development and research. Stop writes before copying a
database file and verify the copy with a read-only integrity check. Local
database files must not be committed.

## PostgreSQL

Production PostgreSQL was not provisioned in this repository. The deployment
operator must establish:

- Scheduled encrypted backups.
- Point-in-time recovery, if required.
- A documented restore runbook.
- Restore verification on a disposable environment.
- Retention and access control.
- Migration rollback criteria.

## Migration recovery

Use `alembic current`, `alembic history` and the migration tests before upgrade.
Do not reset, downgrade or rewrite historical migrations in production.
