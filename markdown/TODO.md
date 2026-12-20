> Note: After a task is done, move it to the `DONE` section.

 - disable source, if has been inactive more than configured
 - move fixing tables from linkguerilla (with tests) update column default states

# Project Backlog and Architectural TODOs
 - can we remove BaseTable, and DbConnection?
 - can we have some code that enabled WAL mode, initializes table correctly?
 - should we move entrybuilder? sourcebuilder from linkguerilla?
 - should we move job services?

## Service & ORM Migration

- **Share business/domain services with `linkguerilla`:**
  - [ ] Update `linkguerilla` to use the shared `linkarchivetools` services instead of implementing duplicate business/domain operations; retain direct mapped-class use where appropriate for application-specific queries.
  - [ ] Document service/session ownership and supported APIs, and verify `linkguerilla` integration before deprecating old service or connection paths.
  - [ ] After consumers have migrated, deprecate reflection-based table access in business services; retain reflection utilities for import/export/backup/update operations on unknown or older schemas.
  - [ ] Audit external consumers before removing `DbConnection` or any reflected service API; remove only in a planned breaking release if compatibility requires it.

- **Consolidate business logic:**
  - [ ] Retain `linkarchivetools/utils/reflected.py` for schema-agnostic import/export/backup/update tools; remove `BaseTable` and `DbConnection` in a planned breaking release after external consumers migrate.

- **Modernize database session management:**

## Database & Model Cleanup

- [ ] Check if classes in `linkarchivetools/model` should be updated judging from table usage in `linkguerilla` (`/home/hunter/WorkDir/git/linkguerilla`).
- [ ] Verify if `linkarchivetools/model/definitions.py` is missing fields or if any are redundant.
- [ ] Perform code analysis of each conversion class (check against `linkguerilla`).
- [ ] Reconcile table categories in `linkarchivetools/tableconfig.py` to align backup sets, dynamic sets, and truncation routines.

## Features & CLI

- [ ] Remove job? — remove entries that are not bookmarks, not permanent, and have no votes.
- [ ] `db2json`: provide export modes `daily`, `yearly`, and `notime` (for bookmarks and news) — check if `db2json.py` should use `DataExportService`.
- [ ] Migrate root-level wrapper scripts (`backup.py`, `db2feeds.py`, `db2json.py`, `dbanalyzer.py`, `dbmerge.py`, `dbupdate.py`, `json2db.py`) to `pyproject.toml` CLI `console_scripts`.

## Testing

- [ ] Investigate how to speed up unit tests.
- [ ] Ensure unit tests clean up test files (no stray `.db` / `.json` databases in the repository root).

# DONE

- [x] Migrate `tests/test_model_*.py` from `DbConnection(...)` to `self.open_session(...)` / `Session(engine)` once the `connection=` compatibility bridge is ready for removal.
- [x] Move fields from `ConfigurationEntry` to `UserConfig`.
- [x] `model/definitions.py` — age classification is in `UserConfig`.
- [x] Define the public service API that `linkguerilla` will consume; keep `model/definitions.py` as the canonical schema and make service methods operate on its mapped classes.
- [x] Add an ORM service/repository base (`OrmService`) that accepts a caller-owned SQLAlchemy `Session`; leave the current reflection-based `BaseTable` available during migration.
- [x] Migrate initial services (`AppLoggingService`, `BackgroundJobService`, `BlockEntryService`) to `OrmService`, preserving public methods where practical.
- [x] Migrate remaining domain services (`Entries`, `Sources`, `EntryVotes`, `EntryTagsService`, `SourceDataService`, `CheckLaterService`, `SocialDataService`, `EntryRulesService`, `SearchViewService`, `UserConfigService`, `EntryTransitionHistoryService`, `EntryVisitHistoryService`) to `OrmService`.
- [x] Migrate `ConfigurationEntryService` to `OrmService`.
- [x] Mark `BaseTable` and `DbConnection` as deprecated.
- [x] Replace `DbConnection` with SQLAlchemy `Session` in `dbupdate.py`, `dbanalyzer.py`, `tests/dbtestcase.py`, and `tests/test_dbupdate.py`.
