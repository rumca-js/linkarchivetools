 - after task is done move it to "DONE" section

# Project Backlog and Architectural TODOs

## Architectural Refactoring
 - remove job? - to remove not bookmarks, not permanents, not votes

 - DB2JSON - provide export daily, yearly, notime (for bookmarks, news)
 - how can we speed up unit tests?
 - unit tests should clean up test files (no stray databases)
 - check if classes in /home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/model should be upated judging from the use of table in  linkguerilla /home/hunter/WorkDir/git/linkguerilla

- verify if definitions.py is missing fields, or if any is redundant

- perform code analysis of each conversion classes (check against linkguerilla)
- 
- Consolidate business logic:
  - Resolve division between linkarchivetools/model/ controllers and linkarchivetools/utils/reflected.py
  - Refactored model operations should utilize consistent declarative mappings rather than mixed reflection

- Share business/domain services with linkguerilla:
  - [ ] Migrate the remaining services in dependency-aware groups, handling multi-table operations and transaction boundaries explicitly.
  - [ ] Update linkguerilla to use the shared linkarchivetools services instead of implementing duplicate business/domain operations; retain direct mapped-class use where it is appropriate for application-specific queries.
  - [ ] Document service/session ownership and supported APIs, and verify linkguerilla integration before deprecating its old service or connection paths.
  - [ ] After consumers have migrated, deprecate reflection-based table access in business services; retain reflection utilities for import/export/backup/update operations on unknown or older schemas.
  - [ ] Audit external consumers before removing `DbConnection` or any reflected service API; remove only in a planned breaking release if compatibility requires it.

- Modernize database session management:
  - Replace DBConnection wrapper (which combines raw engine and connection instances) with standard SQLAlchemy session factory pattern

- CLI entrypoint consolidation:
  - Migrate root-level wrapper scripts (backup.py, db2feeds.py, db2json.py, dbanalyzer.py, dbmerge.py, dbupdate.py, json2db.py) to pyproject.toml CLI console_scripts

- Table grouping unification:
  - Reconcile table categories in tableconfig.py to align backup sets, dynamic sets, and truncation routines

# DONE
  - [x] move fields from ConfigurationEntry to UserConfig
  - [x] models/definitions.py - age classification is in UserConfig
  - [x] Define the public service API that linkguerilla will consume; keep `model/definitions.py` as the canonical schema and make service methods operate on its mapped classes.
  - [x] Add an ORM service/repository base that accepts a caller-owned SQLAlchemy `Session`; leave the current reflection-based `BaseTable` available during migration.
  - [x] Migrate a small set of services first (`AppLoggingService`, `BackgroundJobService`, and `BlockEntryService`), preserving their public methods where practical.
