# Project Specification

Provides classes and functions for link management programs.

## Tech Stack

- Language: Python 3.10+
- Build system: Poetry (poetry-core)
- Core dependencies:
  - sqlalchemy (2.0 declarative mappings and reflection)
  - psycopg2-binary (PostgreSQL dialect driver)
  - webtoolkit (BaseUrl, UrlLocation, PageResponseObject utilities)
  - sympy (expression parsing helper)
  - python-dateutil (timestamp formatting and manipulation)
  - requests (crawling and remote feed verification)
- Development dependencies:
  - black (code formatting)
  - unittest (test suite execution)

## Repository Layout

- linkarchivetools/ - core package
  - model/ - SQLAlchemy declarative models and legacy connection wrapper
    - definitions.py - declarative database schema mapping
    - dbconnection.py - engine, connection, and session lifecycle manager (deprecated, obsolete)
  - services/ - ORM services and domain/table controllers
    - ormservice.py - base ORM service accepting a caller-owned SQLAlchemy Session
    - entries.py - link data query and persistence service
    - sourceservice.py - source CRUD, fetching, and batch refresh service (replaces sources.py)
    - webtools.py - UrlWrapper unifying BaseUrl and RemoteUrl network operations
    - applogging.py - system log event service
    - backgroundjobs.py - asynchronous task queue service
    - configurationentry.py - system configuration record service
    - dataexport.py - data export service
    - entryrules.py - rule matching and tagging service
    - entrytags.py - tag compaction and association service
    - entryvisits.py - transition and visit tracking service
    - entryvotes.py - user rating and vote service
    - linkpolicy.py - URL sanitization and link acceptance policy service
    - searchview.py - search view filter service
    - socialdata.py - external social metadata service
    - sourcedata.py - source metadata service
    - checklater.py - read-later queue service
    - blocklist.py - domain and link blocklist service
    - userconfig.py - user account configuration service
  - builders/ - domain object builders (package scaffold for incoming builders)
  - serializers.py - JSON and RSS channel/atom XML serialization
  - utils/ - query engines and reflection utilities
    - alchemysearch.py - structured query builder translating ASTs to SQLAlchemy filters
    - omnisearch.py - grammar and AST token parser for search syntax
    - reflected.py - dynamic table reflection, bulk copying, and schema generation
  - tableconfig.py - grouping definitions for backup, personal, dynamic, and configuration tables
  - backup.py - PostgreSQL dump, restore, analyze, vacuum, and reindex manager
  - db2feeds.py - RSS extraction and feed database generator
  - db2json.py - SQLite table exporter to chunked JSON records
  - dbanalyzer.py - CLI analysis, inspection, and multi-field search engine
  - dbmerge.py - entry deduplication and multi-database merger
  - dbupdate.py - table creation, truncation, user stripping, and privacy obfuscation
  - json2db.py - JSON record importer into SQLite databases
- tests/ - unittest test suite
- markdown/ - project reference documentation and active work tracking

## Command Reference

- Run full test suite:
```bash
poetry run python -u -m unittest discover -v
```

- Code formatting:
```bash
poetry run black linkarchivetools
```

- Build distribution wheel and tarball:
```bash
poetry build
```

- Analyze database contents:
```bash
poetry run python -m linkarchivetools.dbanalyzer --db path/to/archive.db --summary
```

- Filter and clean database:
```bash
poetry run python -m linkarchivetools.dbupdate --db path/to/archive.db --create-tables
```

## Notes & Gotchas

- `services/__init__.py` imports `dataimport.py`, which imports `builders` at module load time. Services imported by `builders` (such as `sourceservice.py`) must import `EntryBuilder`/`SourceBuilder` lazily inside methods to avoid circular imports.
