# Backup and Recovery

## SQLite local research database

SQLite is for local development and research. Stop writes before copying a
database file and verify the copy with a read-only integrity check. Local
database files must not be committed.

## PostgreSQL deployment

Automated PostgreSQL backup scheduling, retention and restore are not
implemented or verified by this repository. Before production, the operator
must establish:

- Scheduled encrypted backups with restricted access and monitored completion.
- Point-in-time recovery, if required.
- Retention and access control appropriate to the data.
- Restore verification into a newly created, isolated database.
- Migration rollback criteria.

### Safe isolated backup/restore acceptance

1. Use a disposable PostgreSQL instance and a database that contains no
   production data. Record its instance and database identity.
2. Take a custom-format backup using `pg_dump --format=custom --file=<new-file>
   --dbname=<test-database-connection>`. Store credentials in a protected
   password file/secret manager; do not put passwords in command arguments.
3. Create a new, uniquely named empty validation database on the disposable
   instance. Do not use a production database or an existing database name.
4. Restore with `pg_restore --exit-on-error --dbname=<new-validation-database>
   <new-file>`.
5. Compare expected schema/migration revision and application-level row counts
   using read-only queries. Run integrity checks and representative read-only
   application tests.
6. Preserve the backup and logs according to test retention policy, then
   remove only the explicitly named disposable test database through the
   operator's approved procedure.

No PostgreSQL backup/restore operation was run in this verification because no
isolated PostgreSQL service was available.

## Migration recovery

Capture a verified backup before applying migrations. Review `alembic current`,
`alembic history`, and migration test results. Prefer a forward corrective
migration to destructive downgrade/reset operations. Test rollback and restore
on a disposable database first. Never rewrite historical migrations or run a
restore over production as an ad-hoc rollback.
