# Backend Architecture

## Overview

The backend layer comprises database connections, model controllers, dynamic table reflection, query compilers, and serialization utilities.

## Core Modules

### Connection Management
- Location: [dbconnection.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/model/dbconnection.py)
- Class: DBConnection
- Responsibilities: creates SQLAlchemy engines, manages connection instances, and builds sessionmaker instances for SQLite and PostgreSQL databases.

### Table Classification Policies
- Location: [tableconfig.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/tableconfig.py)
- Responsibilities: categorizes tables into functional groups:
  - all tables: complete schema table set
  - backup tables: tables eligible for backup operations
  - dynamic tables: runtime operational tables eligible for clearing (applogging, backgroundjob, keywords)
  - user tables: user-owned data (user, userbookmarks, usertags, uservotes)
  - configuration tables: system and browser configuration records
  - truncate tables: predefined sets for headless or public distribution cleanups

### Services (linkarchivetools/services/)
- OrmService in [ormservice.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/ormservice.py): base ORM service accepting a caller-owned SQLAlchemy Session
- Entries in [entries.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/entries.py): query, insert, and update operations on linkdatamodel
- Sources in [sources.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/sources.py): source registry and crawl status management
- BackgroundJobService in [backgroundjobs.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/backgroundjobs.py): job scheduling, status transitions, and error tracking
- ConfigurationEntryService in [configurationentry.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/configurationentry.py): global runtime parameter storage
- DataExportService in [dataexport.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/dataexport.py): data export tracking and execution
- EntryRulesService in [entryrules.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/entryrules.py): pattern evaluation and rule automation
- EntryTagsService in [entrytags.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/entrytags.py): compacted tag dictionaries and relational tag mappings
- EntryTransitionHistoryService and EntryVisitHistoryService in [entryvisits.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/entryvisits.py): visit metrics and referrer transition logging
- EntryVotes in [entryvotes.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/entryvotes.py): aggregate and individual vote management
- LinkPolicyService in [linkpolicy.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/linkpolicy.py): URL sanitization and link acceptance policy evaluation
- SearchViewService in [searchview.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/searchview.py): dynamic filter views and query persistence
- SocialDataService in [socialdata.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/socialdata.py): external platform metrics and raw response storage
- SourceDataService in [sourcedata.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/sourcedata.py): source operational records and fetch histories
- CheckLaterService in [checklater.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/checklater.py): user reading list state
- BlockEntryService in [blocklist.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/blocklist.py): domain and URL exclusion filtering
- UserConfigService in [userconfig.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/userconfig.py): user preferences key-value store
- AppLoggingService in [applogging.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/services/applogging.py): database-backed system log writer

### Serialization (linkarchivetools/)
- Serializers in [serializers.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/serializers.py): RSS 2.0 XML templates, Atom item formatting, and JSON encoders

### Query Engine (linkarchivetools/utils/)
- Omnisearch in [omnisearch.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/utils/omnisearch.py): recursive descent parser tokenizing search grammar into query AST nodes
- AlchemySearch in [alchemysearch.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/utils/alchemysearch.py): translates Omnisearch AST nodes into SQLAlchemy binary expressions and filter clauses

### Reflection and Bulk Operations (linkarchivetools/utils/)
- ReflectedTable in [reflected.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/utils/reflected.py): inspects arbitrary database tables via SQLAlchemy metadata reflection
- ReflectedEntryTable in [reflected.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/utils/reflected.py): handles schema migrations, table creation, and bulk record insertions
- EntryCopier in [reflected.py](file:///home/hunter/WorkDir/git/linkarchivetools/linkarchivetools/utils/reflected.py): streaming cross-database record copier with deduplication
