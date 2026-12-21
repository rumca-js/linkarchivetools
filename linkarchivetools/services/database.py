"""Database administration service for statistics, table truncation, and cleanup."""

from datetime import datetime, timezone
import logging
import os
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ..model.definitions import (
    EntryCompactedTags,
    EntryTransitionHistory,
    EntryVisitHistory,
    LinkDataModel,
    ReadLater,
    SearchHistory,
    SocialData,
    SourceOperationalData,
    SourcesTable,
)
from .configurationentry import ConfigurationEntryService

logger = logging.getLogger(__name__)

DATABASE_TABLE_METADATA: List[Dict[str, str]] = [
    {
        "table_name": "linkdatamodel",
        "label": "Link Entries",
        "description": "Primary searchable archive links, articles, and bookmarks",
        "icon": "bi-link-45deg",
    },
    {
        "table_name": "sourcedatamodel",
        "label": "Sources",
        "description": "Configured RSS feeds, Email IMAP inboxes, and XPath parsers",
        "icon": "bi-rss",
    },
    {
        "table_name": "sourceoperationaldata",
        "label": "Source Operational Data",
        "description": "Fetch timestamps, content hashes, and error counters for sources",
        "icon": "bi-activity",
    },
    {
        "table_name": "entrycompactedtags",
        "label": "Entry Tags",
        "description": "Relational tag mappings assigned to individual entries",
        "icon": "bi-tags",
    },
    {
        "table_name": "usertags",
        "label": "User Tags",
        "description": "User-defined unique tag keywords",
        "icon": "bi-tag",
    },
    {
        "table_name": "compactedtags",
        "label": "Compacted Tags",
        "description": "Global catalog of unique tags with aggregated counts",
        "icon": "bi-hash",
    },
    {
        "table_name": "backgroundjob",
        "label": "Background Jobs",
        "description": "Asynchronous task queue for feeds and metadata updates",
        "icon": "bi-cpu",
    },
    {
        "table_name": "configurationentry",
        "label": "Configuration",
        "description": "Instance display styles, themes, and storage limit quotas",
        "icon": "bi-gear",
    },
    {
        "table_name": "searchhistory",
        "label": "Search History",
        "description": "Historical search queries recorded for autocomplete",
        "icon": "bi-clock-history",
    },
    {
        "table_name": "entryvisithistory",
        "label": "Visited Entries",
        "description": "Tracking logs and frequency counters for visited entries",
        "icon": "bi-eye",
    },
    {
        "table_name": "readlater",
        "label": "Read Later",
        "description": "Bookmarked entries flagged for deferred reading",
        "icon": "bi-bookmark-check",
    },
    {
        "table_name": "socialdata",
        "label": "Social Data",
        "description": "Cached likes, views, followers, and social engagement metrics",
        "icon": "bi-heart",
    },
    {
        "table_name": "applogging",
        "label": "Application Logs",
        "description": "Structured operational log entries across severity levels",
        "icon": "bi-journal-text",
    },
    {
        "table_name": "entryrules",
        "label": "Entry Rules",
        "description": "Regex pattern rules for blocking, trusting, and auto-tagging",
        "icon": "bi-shield-check",
    },
    {
        "table_name": "blockentrylist",
        "label": "Block Entry Lists",
        "description": "Source URLs of plain text blocklists (e.g. EasyList)",
        "icon": "bi-shield-slash",
    },
    {
        "table_name": "blockentry",
        "label": "Block Entries",
        "description": "Blocked URLs, domains, and patterns extracted from blocklists",
        "icon": "bi-slash-circle",
    },
    {
        "table_name": "entrytransitionhistory",
        "label": "Entry Transitions",
        "description": "Directed navigation transitions between entries with frequency counters",
        "icon": "bi-arrow-left-right",
    },
    {
        "table_name": "dataexport",
        "label": "Data Export",
        "description": "Configured local and scheduled data export profiles",
        "icon": "bi-box-arrow-up",
    },
]


def format_file_size(size_bytes: int) -> str:
    """Formats a raw byte count into a human-readable file size string."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    if size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


class DatabaseService:
    """Session-based service for database metadata, table counts, truncation, and cleanup."""

    def __init__(self, session: Session) -> None:
        if session is None:
            raise ValueError("A SQLAlchemy session is required")
        self.session = session

    def _resolve_db_path(self, engine: Optional[Engine] = None) -> str:
        target_engine = engine
        if target_engine is None:
            bind = self.session.get_bind()
            if isinstance(bind, Engine):
                target_engine = bind
            elif hasattr(bind, "engine"):
                target_engine = bind.engine
        if target_engine is not None and target_engine.url and target_engine.url.database:
            return str(target_engine.url.database)
        return ":memory:"

    def get_database_info(
        self,
        engine: Optional[Engine] = None,
        default_title: str = "Link Archive",
        default_description: str = "",
    ) -> Dict[str, Any]:
        """Collects database metadata, file metrics, and table row counts."""
        config = ConfigurationEntryService(session=self.session).get()

        db_path_str = self._resolve_db_path(engine=engine)
        file_size_bytes = 0
        date_created_str = "—"
        date_modified_str = "—"
        is_memory = db_path_str == ":memory:"

        if not is_memory and os.path.exists(db_path_str):
            try:
                st = os.stat(db_path_str)
                file_size_bytes = st.st_size
                date_created_str = datetime.fromtimestamp(
                    st.st_ctime, tz=timezone.utc
                ).strftime("%Y-%m-%d %H:%M:%S")
                date_modified_str = datetime.fromtimestamp(
                    st.st_mtime, tz=timezone.utc
                ).strftime("%Y-%m-%d %H:%M:%S")
            except Exception as err:
                logger.warning(
                    "Could not read stat for database file %s: %s", db_path_str, err
                )

        try:
            stmt = select(func.max(SourceOperationalData.date_fetched))
            last_fetch_dt = self.session.execute(stmt).scalar()
            if last_fetch_dt:
                date_last_refresh_str = last_fetch_dt.strftime("%Y-%m-%d %H:%M:%S")
            else:
                date_last_refresh_str = date_modified_str
        except Exception:
            date_last_refresh_str = date_modified_str

        tables_counts: Dict[str, int] = {}
        tables_detailed: List[Dict[str, Any]] = []

        for meta in DATABASE_TABLE_METADATA:
            t_name = meta["table_name"]
            try:
                count = (
                    self.session.execute(
                        text(f"SELECT count(*) FROM {t_name}")
                    ).scalar()
                    or 0
                )
            except Exception:
                count = 0
            tables_counts[t_name] = count
            tables_detailed.append(
                {
                    "table_name": t_name,
                    "label": meta["label"],
                    "description": meta["description"],
                    "icon": meta["icon"],
                    "count": count,
                }
            )

        return {
            "database_name": config.instance_title or default_title,
            "database_description": config.instance_description or default_description,
            "database_type": (
                "SQLite 3 (:memory:)" if is_memory else "SQLite 3 (WAL mode)"
            ),
            "database_file": db_path_str,
            "file_size_bytes": file_size_bytes,
            "file_size_formatted": (
                "0 B (In-Memory)" if is_memory else format_file_size(file_size_bytes)
            ),
            "remote_url": config.instance_internet_location,
            "date_created": date_created_str,
            "date_last_modified": date_modified_str,
            "date_last_refresh": date_last_refresh_str,
            "tables": tables_counts,
            "tables_detailed": tables_detailed,
        }

    def update_database_name(self, instance_title: str) -> str:
        """Updates the display name on ConfigurationEntry."""
        cleaned = instance_title.strip()
        if not cleaned:
            raise ValueError("Database display name cannot be empty.")

        config = ConfigurationEntryService(session=self.session).update(
            {"instance_title": cleaned}
        )
        return config.instance_title

    def _clear_model_table(self, model_class: Any) -> int:
        result = self.session.execute(delete(model_class))
        self.session.flush()
        return result.rowcount or 0

    def clear_search_history(self) -> int:
        """Clears all records in the searchhistory table."""
        return self._clear_model_table(SearchHistory)

    def clear_visited_entries(self) -> int:
        """Clears all records in the entryvisithistory table."""
        return self._clear_model_table(EntryVisitHistory)

    def clear_read_later(self) -> int:
        """Clears all records in the readlater table."""
        return self._clear_model_table(ReadLater)

    def clear_social_data(self) -> int:
        """Clears all records in the socialdata table."""
        return self._clear_model_table(SocialData)

    def clear_sources(self) -> Dict[str, int]:
        """
        Clears sourcedatamodel and sourceoperationaldata, unlinking LinkDataModel.source_id.
        """
        self.session.execute(update(LinkDataModel).values(source_id=None))
        op_count = self._clear_model_table(SourceOperationalData)
        src_count = self._clear_model_table(SourcesTable)
        return {
            "sourceoperationaldata": op_count,
            "sourcedatamodel": src_count,
        }

    def clear_links(self) -> Dict[str, int]:
        """
        Clears linkdatamodel and dependent tables (tags, social data, read later,
        visit history, transition history).
        """
        tags_count = self._clear_model_table(EntryCompactedTags)
        social_count = self._clear_model_table(SocialData)
        rl_count = self._clear_model_table(ReadLater)
        visit_count = self._clear_model_table(EntryVisitHistory)
        trans_count = self._clear_model_table(EntryTransitionHistory)
        link_count = self._clear_model_table(LinkDataModel)
        return {
            "entrycompactedtags": tags_count,
            "socialdata": social_count,
            "readlater": rl_count,
            "entryvisithistory": visit_count,
            "entrytransitionhistory": trans_count,
            "linkdatamodel": link_count,
        }

    def truncate_table(self, table_name: str) -> int:
        """
        Deletes all rows from an allow-listed table in DATABASE_TABLE_METADATA.
        """
        allowed = {m["table_name"] for m in DATABASE_TABLE_METADATA}
        if table_name not in allowed:
            raise ValueError(
                f"Table '{table_name}' is not in the list of manageable tables."
            )

        result = self.session.execute(text(f"DELETE FROM {table_name}"))
        self.session.flush()
        return result.rowcount or 0
