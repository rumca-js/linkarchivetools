"""
Source Service Implementation for LinkArchiveTools.

Coordinates source lifecycle operations, single and batch fetching,
operational hash checking (page_hash, body_hash), feed entry extraction
into linkdatamodel, consecutive error tracking, and progress polling status.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import warnings

from sqlalchemy import String, case, cast, delete, func, or_, select
from sqlalchemy.orm import Session
from webtoolkit.utils.emailreader import EmailReader

from ..model.definitions import (
    BackgroundJob,
    BackgroundJobHistory,
    ConfigurationEntry,
    LinkDataModel,
    SourceOperationalData,
    SourcesTable,
)
from .applogging import AppLoggingService
from .backgroundjobs import BackgroundJobService
from .configurationentry import ConfigurationEntryService
from .credentials import CredentialsService
from .entries import Entries
from .ormservice import OrmService
from .sourcedata import SourceDataService
from .webtools import UrlWrapper

try:
    from bs4 import MarkupResemblesLocatorWarning

    # Suppress BeautifulSoup markup locator warning
    warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)
except ImportError:
    pass

JOB_LINK_UPDATE_DATA = BackgroundJobService.JOB_LINK_UPDATE_DATA
DEFAULT_SOURCE_REFRESH_SECONDS = 3600

logger = logging.getLogger(__name__)


def _require_session(session: Optional[Session]) -> Session:
    if session is None:
        raise ValueError("A SQLAlchemy session is required")
    return session


def _outdated_condition(default_period: int = DEFAULT_SOURCE_REFRESH_SECONDS):
    """
    Returns a SQLAlchemy WHERE condition that is True when a source is outdated.

    A source is outdated when:
      - date_fetched IS NULL, OR
      - date_fetched + source.fetch_period (or default_period if NULL/0) < now (UTC)
    """
    effective_period = case(
        (SourcesTable.fetch_period > 0, SourcesTable.fetch_period),
        else_=default_period,
    )
    modifier = "+" + cast(effective_period, String) + " seconds"
    return or_(
        SourceOperationalData.date_fetched.is_(None),
        func.datetime(SourceOperationalData.date_fetched, modifier)
        < func.datetime("now"),
    )


def _get_outdated_sources(
    session: Session,
    max_age_seconds: int = DEFAULT_SOURCE_REFRESH_SECONDS,
    limit: Optional[int] = None,
) -> List[SourcesTable]:
    """
    Returns enabled sources whose next scheduled fetch is overdue.
    """
    stmt = (
        select(SourcesTable)
        .outerjoin(
            SourceOperationalData,
            SourcesTable.id == SourceOperationalData.source_id,
        )
        .where(SourcesTable.enabled == True)
        .where(_outdated_condition(max_age_seconds))
        .order_by(SourceOperationalData.date_fetched.asc().nullsfirst())
    )
    if limit is not None and limit > 0:
        stmt = stmt.limit(limit)
    return list(session.execute(stmt).scalars().all())


def _apply_retention_filters(stmt: Any, config: Optional[ConfigurationEntry]) -> Any:
    """
    Applies exclusion filters on entry queries based on ConfigurationEntry switches.
    """
    if config is None:
        return stmt

    if not getattr(config, "allow_remove_permanent_entries", False):
        stmt = stmt.where(
            (LinkDataModel.permanent == False) | (LinkDataModel.permanent == None)
        )

    if not getattr(config, "allow_remove_bookmarked_entries", False):
        stmt = stmt.where(
            (LinkDataModel.bookmarked == False) | (LinkDataModel.bookmarked == None)
        )

    threshold = getattr(config, "remove_entry_vote_threshold", 0) or 0
    if not getattr(config, "allow_remove_votes_entries", False):
        stmt = stmt.where(
            (LinkDataModel.page_rating_votes == None)
            | (LinkDataModel.page_rating_votes <= threshold)
        )
    elif threshold > 0:
        stmt = stmt.where(
            (LinkDataModel.page_rating_votes == None)
            | (LinkDataModel.page_rating_votes <= threshold)
        )

    return stmt


class SourceService(OrmService):
    """
    Service coordinating source CRUD, feed fetching, and background batch updates.
    """

    model_class = SourcesTable

    SOURCE_TYPE_RSS = "RSS"
    SOURCE_TYPE_PARSE = "PARSE"
    SOURCE_TYPE_EMAIL = "EMAIL"

    def add(self, source_url, source_type=""):
        if self.exists(source_url):
            return None

        source = SourcesTable(
            url=source_url,
            source_type=source_type,
        )
        self.session.add(source)
        self._finish_write()
        return source.id

    def set(self, source_url, source_properties=None, source_type=""):
        link = source_url

        title = None
        language = None
        favicon = None

        if source_properties:
            title = source_properties.get("title", None)
            language = source_properties.get("language", None)
            favicon = source_properties.get("thumbnail", None)

        source = self.get_with_url(link)
        if source:
            if title:
                source.title = title
            if favicon:
                source.favicon = favicon
            if language:
                source.language = language
            source.source_type = source_type

            self._finish_write()
            return source.id

        source = SourcesTable(
            url=link,
            source_type=source_type,
            title=title or "",
            language=language or "",
            favicon=favicon or "",
        )
        self.session.add(source)
        self._finish_write()
        return source.id

    def update(self, source, url_obj=None):
        if not source or not source.enabled:
            return None
        return self.fetch_source(source.id, session=self.session)

    def enable(self, source):
        return self.update_properties(source=source, properties={"enabled": True})

    def disable(self, source):
        return self.update_properties(source=source, properties={"enabled": False})

    def error(self, source):
        sd_controller = SourceDataService(session=self.session)
        sd_controller.error(source)
        if self._owns_session:
            self.session.commit()

    def get_all(self):
        return list(self.session.scalars(select(SourcesTable)))

    def update_all(self):
        for source in self.get_all():
            self.update(source=source)

    def process_all(self):
        for source in self.get_all():
            self.process(source=source)

    def process(self, source=None, id=None):
        if source is None and id is not None:
            source = self.get(id=id)

        if source is None:
            return None

        return self.fetch_source(source.id, session=self.session)

    def update_properties(self, source, properties):
        db_source = self.get(source.id)
        if not db_source:
            return None
        for key, value in properties.items():
            setattr(db_source, key, value)
        self._finish_write()
        return db_source.id

    def delete_entries(self, source):
        """Remove all entries with source_url matching source.url."""
        if source:
            self.session.execute(
                delete(LinkDataModel).where(LinkDataModel.source_url == source.url)
            )
            self._finish_write()

    def delete(self, id):
        """Delete a source and its operational data, unlinking associated entries."""
        source = self.get(id)
        if not source:
            return False

        self.session.execute(
            delete(SourceOperationalData).where(SourceOperationalData.source_id == id)
        )
        self.session.execute(
            LinkDataModel.__table__.update()
            .where(LinkDataModel.source_id == id)
            .values(source_id=None)
        )
        self.session.delete(source)
        self._finish_write()
        return True

    def get_with_url(self, source_url):
        return self.session.scalar(
            select(SourcesTable).where(SourcesTable.url == source_url).limit(1)
        )

    def exists(self, source_url):
        return (
            self.session.scalar(
                select(SourcesTable.id).where(SourcesTable.url == source_url).limit(1)
            )
            is not None
        )

    @classmethod
    def get_refresh_status(cls, session: Session) -> Dict[str, Any]:
        """
        Returns status of source refresh background jobs from the database queue.
        """
        sess = _require_session(session)
        stmt = (
            select(BackgroundJob)
            .where(
                BackgroundJob.job.in_(("process-source", "JOB_PROCESS_SOURCE")),
                BackgroundJob.enabled == True,
            )
            .order_by(BackgroundJob.priority.asc(), BackgroundJob.date_created.asc())
        )
        pending_jobs = list(sess.execute(stmt).scalars().all())
        pending_count = len(pending_jobs)

        if not pending_jobs:
            return {
                "is_running": False,
                "total_sources": 0,
                "completed_sources": 0,
                "current_source_title": "",
                "percentage": 100.0,
                "errors_encountered": 0,
            }

        recent_cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
        hist_stmt = select(func.count(BackgroundJobHistory.id)).where(
            BackgroundJobHistory.job.in_(("process-source", "JOB_PROCESS_SOURCE")),
            BackgroundJobHistory.date_created >= recent_cutoff,
        )
        completed_count = sess.execute(hist_stmt).scalar() or 0
        total_sources = pending_count + completed_count
        percentage = (
            round((completed_count / total_sources) * 100.0, 1)
            if total_sources > 0
            else 0.0
        )

        current_title = ""
        first_job = pending_jobs[0]
        if first_job.subject and first_job.subject.isdigit():
            src = sess.get(SourcesTable, int(first_job.subject))
            if src:
                current_title = src.title or src.url

        return {
            "is_running": True,
            "total_sources": total_sources,
            "completed_sources": completed_count,
            "current_source_title": current_title or f"Source #{first_job.subject}",
            "percentage": percentage,
            "errors_encountered": 0,
        }

    @classmethod
    def start_batch_refresh(
        cls,
        source_ids: Optional[List[int]] = None,
        include_errors: bool = True,
        session: Optional[Session] = None,
    ) -> int:
        """
        Enqueues background jobs to refresh outdated or error sources.

        :param source_ids: Specific list of source IDs (if None, all outdated)
        :param include_errors: Whether to also include sources with consecutive errors
        :param session: Active database session
        :return: Count of queued sources
        """
        sess = _require_session(session)

        target_ids: List[int] = []
        if source_ids:
            target_ids = list(source_ids)
        else:
            config = ConfigurationEntryService(session=sess).get()
            default_period = int(
                config.sources_refresh_period or DEFAULT_SOURCE_REFRESH_SECONDS
            )
            outdated = _get_outdated_sources(sess, max_age_seconds=default_period)
            target_ids = [s.id for s in outdated]

            if include_errors:
                stmt = (
                    select(SourcesTable.id)
                    .join(
                        SourceOperationalData,
                        SourcesTable.id == SourceOperationalData.source_id,
                    )
                    .where(SourcesTable.enabled == True)
                    .where(SourceOperationalData.consecutive_errors > 0)
                )
                error_ids = list(sess.execute(stmt).scalars().all())
                for eid in error_ids:
                    if eid not in target_ids:
                        target_ids.append(eid)

        if not target_ids:
            return 0

        job_svc = BackgroundJobService(session=sess)
        queued_count = 0
        for sid in target_ids:
            job_svc.create_single_job(
                job_name="process-source",
                subject=str(sid),
                priority=1,
                enabled=True,
            )
            queued_count += 1

        sess.commit()
        return queued_count

    @classmethod
    def fetch_source(
        cls,
        source_id: int,
        session: Session,
    ) -> Dict[str, Any]:
        """
        Fetches a single source from the internet, verifies hashes, extracts feed entries,
        and persists new LinkDataModel records.

        :param source_id: ID of the source to refresh
        :param session: Active database session
        :return: Result dictionary with success, message, status, entries_added
        """
        return cls._execute_fetch(source_id, _require_session(session))

    @classmethod
    def is_source_blocked(
        cls,
        source: SourcesTable,
        session: Session,
    ) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether a source's URL matches any blocking EntryRules or BlockEntry patterns.

        :param source: SourcesTable instance
        :param session: Active database session
        :return: Tuple of (is_blocked: bool, reason: Optional[str])
        """
        if not source or not source.url:
            return False, None

        from ..builders import SourceBuilder

        raw_url = (source.url or "").strip()
        builder = SourceBuilder(session=session)
        cleaned_url = builder.sanitize_url(raw_url)

        allowed, reason = builder.check_rules_and_blocks(
            cleaned_url,
            raw_url=raw_url,
            source=source,
            title=source.title,
            description=getattr(source, "description", None),
        )
        if not allowed:
            return True, reason

        return False, None

    @classmethod
    def normalize_source_type(cls, source_type: Optional[str]) -> str:
        """
        Normalizes source type strings to official uppercase constants.
        Defaults to SOURCE_TYPE_RSS if empty, whitespace, or invalid.
        """
        if not source_type or not str(source_type).strip():
            return cls.SOURCE_TYPE_RSS

        cleaned = str(source_type).strip().upper()
        if cleaned in (
            cls.SOURCE_TYPE_RSS,
            cls.SOURCE_TYPE_EMAIL,
            cls.SOURCE_TYPE_PARSE,
        ):
            return cleaned
        return cls.SOURCE_TYPE_RSS

    @classmethod
    def fix_source_type(
        cls,
        source: SourcesTable,
        session: Optional[Session] = None,
    ) -> str:
        """
        Validates and fixes source.source_type on the model instance and in the session.
        If source_type is unset or invalid, sets it to SOURCE_TYPE_RSS.
        """
        normalized = cls.normalize_source_type(source.source_type)
        if source.source_type != normalized:
            logger.info(
                "Fixing invalid source_type '%s' for source #%s to '%s'",
                source.source_type,
                getattr(source, "id", None),
                normalized,
            )
            source.source_type = normalized
            if session is not None:
                session.flush()
        return normalized

    @classmethod
    def _execute_fetch(cls, source_id: int, session: Session) -> Dict[str, Any]:
        source = session.get(SourcesTable, source_id)
        if not source:
            return {
                "success": False,
                "consume": True,
                "source_id": source_id,
                "error": "Source not found",
                "status": "error",
            }

        # Fix invalid/unset source_type before actual processing
        cls.fix_source_type(source, session=session)

        # Check if source.url matches entry rules (block), or blockentry
        blocked, reason = cls.is_source_blocked(source, session)
        if blocked:
            source_title = source.title or source.url
            source_url = source.url
            logger.info(
                "Removing source #%d (%s) because it is blocked: %s",
                source_id,
                source_url,
                reason,
            )

            # Record in applogging
            try:
                AppLoggingService(session=session).warning(
                    info_text=f"Source #{source_id} removed (blocked)",
                    detail_text=f"Source '{source_title}' ({source_url}) was removed during fetch: {reason}",
                )
            except Exception as log_err:
                logger.warning(
                    "Failed to record source removal in applogging: %s", log_err
                )

            # Remove source and unlink its entries
            cls(session=session).delete(source_id)
            session.commit()

            return {
                "success": True,
                "consume": True,
                "source_id": source_id,
                "status": "removed",
                "message": f"Source #{source_id} removed: {reason}",
                "reason": reason,
            }

        op_data = (
            session.execute(
                select(SourceOperationalData).where(
                    SourceOperationalData.source_id == source_id
                )
            )
            .scalars()
            .first()
        )

        if op_data is None:
            op_data = SourceOperationalData(
                source_id=source_id,
                consecutive_errors=0,
                number_of_entries=0,
            )
            session.add(op_data)
            session.flush()

        if source.source_type == cls.SOURCE_TYPE_EMAIL:
            return cls._execute_fetch_email(source, op_data, session)
        elif source.source_type == cls.SOURCE_TYPE_PARSE:
            return cls._execute_fetch_parse(source, op_data, session)
        else:
            return cls._execute_fetch_rss(source, op_data, session)

    @classmethod
    def _record_fetch_error(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
        error_msg: str,
        status: str = "error",
        consume: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Records a fetch failure on source operational data and commits the error state.
        """
        op_data.consecutive_errors = (op_data.consecutive_errors or 0) + 1
        op_data.date_fetched = datetime.now(timezone.utc)
        session.commit()
        if consume is None:
            consume = True
        return {
            "success": False,
            "consume": consume,
            "source_id": source.id,
            "error": error_msg,
            "status": status,
        }

    @classmethod
    def _record_operational_unchanged(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
    ) -> Dict[str, Any]:
        """
        Updates source operational tracking data when payload hash matches existing hash.
        """
        logger.info(
            "Source %s (%s) hash unchanged, skipping entry parse",
            source.id,
            source.title,
        )
        now_utc = datetime.now(timezone.utc)
        op_data.date_fetched = now_utc
        op_data.date_successful_fetch = now_utc
        op_data.consecutive_errors = 0
        session.commit()
        return {
            "success": True,
            "consume": True,
            "source_id": source.id,
            "status": "unchanged",
            "message": "Content unchanged (hash match).",
            "entries_added": 0,
        }

    @classmethod
    def _save_entries(
        cls,
        raw_entries: List[Dict[str, Any]],
        source: SourcesTable,
        session: Session,
    ) -> int:
        """
        Builds and saves LinkDataModel records from extracted raw feed/email entries.
        """
        from ..builders import EntryBuilder

        builder = EntryBuilder(session=session)
        entries_added = 0

        for item in raw_entries:
            link = (item.get("link") or "").strip()
            if not link:
                continue

            if source and source.xpath and source.xpath.strip():
                try:
                    if not re.match(source.xpath.strip(), link):
                        continue
                except re.error as err:
                    logger.warning(
                        "Invalid re.match pattern '%s' for source #%s: %s",
                        source.xpath,
                        source.id,
                        err,
                    )

            entry_age = item.get("age")
            if entry_age is None and source is not None:
                entry_age = source.age if source.age is not None else 0

            created_entry = builder.build_and_save(
                link=link,
                title=item.get("title"),
                description=item.get("description"),
                source=source,
                thumbnail=item.get("thumbnail"),
                author=item.get("author"),
                album=item.get("album"),
                language=item.get("language"),
                age=entry_age,
                date_published=item.get("date_published"),
                tags=item.get("tags") if isinstance(item.get("tags"), list) else None,
                commit=False,
            )
            if created_entry is not None:
                entries_added += 1

        session.flush()
        return entries_added

    @classmethod
    def _remove_unlisted_entries(
        cls,
        source: SourcesTable,
        raw_entries: List[Dict[str, Any]],
        session: Session,
    ) -> int:
        """
        Removes entries associated with this source (matching source_id) that are no longer
        present in the latest fetched feed entries, if remove_unlisted_entries is enabled.
        Respects protection switches on ConfigurationEntry (permanent, bookmarked, votes).
        """
        from ..builders import EntryBuilder

        config = ConfigurationEntryService(session=session).get()
        if not getattr(config, "remove_unlisted_entries", False):
            return 0

        builder = EntryBuilder(session=session, config=config)
        active_links = set()
        for item in raw_entries:
            link = (item.get("link") or "").strip()
            if not link:
                continue
            active_links.add(link)
            active_links.add(link.rstrip("/"))
            cleaned = builder.sanitize_url(link)
            if cleaned:
                active_links.add(cleaned)
                active_links.add(cleaned.rstrip("/"))

        stmt = select(LinkDataModel).where(LinkDataModel.source_id == source.id)
        stmt = _apply_retention_filters(stmt, config)
        existing_entries = list(session.execute(stmt).scalars().all())

        to_remove_ids: List[int] = []
        for entry in existing_entries:
            entry_link = (entry.link or "").strip()
            if not entry_link:
                to_remove_ids.append(entry.id)
                continue

            cleaned_entry_link = builder.sanitize_url(entry_link)
            if (
                entry_link not in active_links
                and entry_link.rstrip("/") not in active_links
                and cleaned_entry_link not in active_links
                and cleaned_entry_link.rstrip("/") not in active_links
            ):
                to_remove_ids.append(entry.id)

        if not to_remove_ids:
            return 0

        entries_svc = Entries(session=session)
        for entry_id in to_remove_ids:
            entries_svc.delete(entry_id)

        removed_count = len(to_remove_ids)
        logger.info(
            "Removed %d unlisted entries for source #%d (%s).",
            removed_count,
            source.id,
            source.title,
        )
        return removed_count

    @classmethod
    def _update_operational_success(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
        page_hash: Optional[bytes] = None,
        body_hash: Optional[bytes] = None,
        entries_added: int = 0,
        entries_removed: int = 0,
    ) -> Dict[str, Any]:
        """
        Updates source operational tracking data after a successful fetch cycle.
        """
        total_source_entries = (
            session.execute(
                select(func.count(LinkDataModel.id)).where(
                    LinkDataModel.source_id == source.id
                )
            ).scalar()
            or 0
        )

        now_utc = datetime.now(timezone.utc)
        op_data.page_hash = page_hash
        op_data.body_hash = body_hash
        op_data.number_of_entries = total_source_entries
        op_data.consecutive_errors = 0
        op_data.date_fetched = now_utc
        op_data.date_successful_fetch = now_utc

        session.commit()

        msg = (
            f"Successfully refreshed {source.title}: {entries_added} new entries added."
        )
        if entries_removed:
            msg = f"Successfully refreshed {source.title}: {entries_added} new entries added, {entries_removed} unlisted entries removed."

        return {
            "success": True,
            "consume": True,
            "source_id": source.id,
            "status": "completed",
            "message": msg,
            "entries_added": entries_added,
            "entries_removed": entries_removed,
        }

    @classmethod
    def _update_source_title(
        cls,
        source: SourcesTable,
        fetched_title: Optional[str],
    ) -> None:
        """
        Updates source.title from fetched feed/page metadata only when the existing
        title is empty or matches source.url, preserving user-customized titles.
        """
        cleaned_title = (fetched_title or "").strip()
        if not cleaned_title:
            return

        current_title = (source.title or "").strip()
        source_url = (source.url or "").strip()
        if (
            not current_title
            or current_title == source_url
            or (source_url and current_title.rstrip("/") == source_url.rstrip("/"))
        ):
            source.title = cleaned_title

    @classmethod
    def _execute_source_pipeline(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
        extractor: Any,
    ) -> Dict[str, Any]:
        """
        Unified fetch pipeline coordinating protocol-specific extraction, change detection,
        entry persistence via EntryBuilder, and operational data tracking.
        """
        result = extractor.extract(source, op_data, session)
        if result.error:
            return cls._record_fetch_error(
                source, op_data, session, result.error, consume=result.consume
            )

        if result.is_unchanged:
            return cls._record_operational_unchanged(source, op_data, session)

        cls._update_source_title(source, result.title)
        entries_added = cls._save_entries(result.raw_entries, source, session)
        entries_removed = cls._remove_unlisted_entries(
            source, result.raw_entries, session
        )
        return cls._update_operational_success(
            source=source,
            op_data=op_data,
            session=session,
            page_hash=result.page_hash,
            body_hash=result.body_hash,
            entries_added=entries_added,
            entries_removed=entries_removed,
        )

    @classmethod
    def _execute_fetch_rss(cls, source, op_data, session: Session) -> Dict[str, Any]:
        """
        Executes fetch pipeline for RSS and web feeds.
        """
        return cls._execute_source_pipeline(
            source, op_data, session, RssSourceExtractor
        )

    @classmethod
    def get_email_link(cls, source, creds, email):
        """
        Constructs standard internal URI for email messages.
        """
        return "email://{}/{}/{}".format(source.url, creds.username, email.id)

    @classmethod
    def _execute_fetch_email(cls, source, op_data, session: Session) -> Dict[str, Any]:
        """
        Executes fetch pipeline for email sources.
        """
        return cls._execute_source_pipeline(
            source, op_data, session, EmailSourceExtractor
        )

    @classmethod
    def _execute_fetch_parse(cls, source, op_data, session: Session) -> Dict[str, Any]:
        """
        Executes fetch pipeline for parse sources.
        """
        return cls._execute_source_pipeline(
            source, op_data, session, ParseSourceExtractor
        )


class FetchExtractionResult:
    """
    Data container holding the result of a source extraction operation.
    """

    def __init__(
        self,
        raw_entries: Optional[List[Dict[str, Any]]] = None,
        page_hash: Optional[bytes] = None,
        body_hash: Optional[bytes] = None,
        is_unchanged: bool = False,
        error: Optional[str] = None,
        consume: Optional[bool] = None,
        title: Optional[str] = None,
    ) -> None:
        self.raw_entries = raw_entries or []
        self.page_hash = page_hash
        self.body_hash = body_hash
        self.is_unchanged = is_unchanged
        self.error = error
        self.consume = consume
        self.title = title


def _extract_web_title(web_client: UrlWrapper, source: SourcesTable) -> Optional[str]:
    """Safely extracts a non-empty page/feed title from UrlWrapper."""
    try:
        return web_client.get_title()
    except Exception as err:
        logger.debug("Error extracting title for source %s: %s", source.id, err)
        return None


class RssSourceExtractor:
    """
    Extractor strategy for RSS / Atom / Web feeds using UrlWrapper.
    Handles network download, hash calculation, and feed entry parsing.
    """

    @classmethod
    def extract(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
    ) -> FetchExtractionResult:
        try:
            web_client = UrlWrapper(url=source.url, session=session, timeout_s=15)
            response = web_client.get_response()
            if response is None:
                err_msg = (
                    f"Failed to fetch content from {source.url} (no response received)"
                )
                logger.warning(
                    "Failed to fetch source %s (%s): %s", source.id, source.url, err_msg
                )
                return FetchExtractionResult(
                    error=f"Network download error: {err_msg}",
                    consume=True,
                )

            if not response.is_valid():
                status = response.get_status_code()
                err_detail = (
                    "; ".join(response.errors)
                    if getattr(response, "errors", None)
                    else ""
                )
                err_msg = f"HTTP status {status} when fetching {source.url}" + (
                    f": {err_detail}" if err_detail else ""
                )
                logger.warning(
                    "Failed to fetch source %s (%s): %s", source.id, source.url, err_msg
                )
                return FetchExtractionResult(
                    error=f"Network download error: {err_msg}",
                    consume=True,
                )

            content_str = web_client.get_text()
            if content_str is None:
                err_msg = f"No text content returned for source {source.url}"
                logger.warning(
                    "Failed to fetch source %s (%s): %s", source.id, source.url, err_msg
                )
                return FetchExtractionResult(
                    error=f"Network download error: {err_msg}",
                    consume=True,
                )

            content_binary = response.get_binary()
            if content_binary is not None:
                content_bytes = content_binary
            else:
                content_bytes = content_str.encode("utf-8", errors="replace")

        except Exception as err:
            logger.warning(
                "Failed to fetch source %s (%s): %s", source.id, source.url, err
            )
            return FetchExtractionResult(
                error=f"Network download error: {err}",
                consume=True,
            )

        # Calculate hashes
        page_hash = hashlib.sha256(content_bytes).digest()
        body_hash = page_hash

        # Check for operational hash equality
        if op_data.page_hash and op_data.page_hash == page_hash:
            return FetchExtractionResult(
                page_hash=page_hash,
                body_hash=body_hash,
                is_unchanged=True,
            )

        # Parse RSS / Feed entries
        try:
            raw_entries = web_client.get_entries() or []
            if source.xpath and source.xpath.strip():
                pattern = source.xpath.strip()
                filtered = []
                for entry in raw_entries:
                    link = (entry.get("link") or "").strip()
                    try:
                        if re.match(pattern, link):
                            filtered.append(entry)
                    except re.error as err:
                        logger.warning(
                            "Invalid re.match pattern '%s' for source %s: %s",
                            pattern,
                            source.id,
                            err,
                        )
                        filtered.append(entry)
                raw_entries = filtered
        except Exception as err:
            logger.warning("Error parsing RSS feed for source %s: %s", source.id, err)
            return FetchExtractionResult(
                error=f"Feed parsing error: {err}", consume=True
            )

        return FetchExtractionResult(
            raw_entries=raw_entries,
            page_hash=page_hash,
            body_hash=body_hash,
            is_unchanged=False,
            title=_extract_web_title(web_client, source),
        )


class EmailSourceExtractor:
    """
    Extractor strategy for email sources using EmailReader.
    Handles credentials lookup, IMAP connection, and email retrieval.
    Does not compute content hashes.
    """

    @classmethod
    def extract(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
    ) -> FetchExtractionResult:
        try:
            creds = CredentialsService(session=session).get_credential(
                source.credentials_id
            )
            if not creds:
                raise ValueError(
                    f"Credentials not found for email source {source.id} (credentials_id={source.credentials_id})"
                )

            web_client = EmailReader(server=source.url)
            connect_status = web_client.connect(
                username=creds.username, password=creds.password
            )

            if not connect_status:
                raise ConnectionError(
                    f"Email connection error when fetching {source.url}"
                )

        except Exception as err:
            logger.warning(
                "Failed to fetch source %s (%s): %s", source.id, source.url, err
            )
            return FetchExtractionResult(
                error=f"Network download error: {err}", consume=True
            )

        # Retrieve emails and convert to raw entry dictionaries
        try:
            raw_entries = []
            emails = web_client.get_emails()
            for email in emails:
                raw_entries.append(
                    {
                        "title": email.title,
                        "date_published": email.date_published,
                        "description": email.body,
                        "author": email.author,
                        "link": SourceService.get_email_link(source, creds, email),
                    }
                )
        except Exception as err:
            logger.warning("Error reading emails for source %s: %s", source.id, err)
            return FetchExtractionResult(
                error=f"Email reading error: {err}", consume=True
            )

        return FetchExtractionResult(
            raw_entries=raw_entries,
            page_hash=None,
            body_hash=None,
            is_unchanged=False,
        )


class ParseSourceExtractor:
    """
    Extractor strategy for parse sources using UrlWrapper.
    Extracts embedded links matching patterns.
    """

    @classmethod
    def extract(
        cls,
        source: SourcesTable,
        op_data: SourceOperationalData,
        session: Session,
    ) -> FetchExtractionResult:
        try:
            web_client = UrlWrapper(url=source.url, session=session, timeout_s=15)
            response = web_client.get_response()
            if response is None:
                err_msg = (
                    f"Failed to fetch content from {source.url} (no response received)"
                )
                logger.warning(
                    "Failed to fetch source %s (%s): %s", source.id, source.url, err_msg
                )
                return FetchExtractionResult(
                    error=f"Network download error: {err_msg}",
                    consume=True,
                )

            if not response.is_valid():
                status = response.get_status_code()
                err_detail = (
                    "; ".join(response.errors)
                    if getattr(response, "errors", None)
                    else ""
                )
                err_msg = f"HTTP status {status} when fetching {source.url}" + (
                    f": {err_detail}" if err_detail else ""
                )
                logger.warning(
                    "Failed to fetch source %s (%s): %s", source.id, source.url, err_msg
                )
                return FetchExtractionResult(
                    error=f"Network download error: {err_msg}",
                    consume=True,
                )

        except Exception as err:
            logger.warning(
                "Failed to fetch source %s (%s): %s", source.id, source.url, err
            )
            return FetchExtractionResult(
                error=f"Network download error: {err}",
                consume=True,
            )

        page_hash = web_client.get_hash()
        body_hash = web_client.get_body_hash()

        # Check for operational hash equality
        if op_data.page_hash and op_data.page_hash == page_hash:
            return FetchExtractionResult(
                page_hash=page_hash,
                body_hash=body_hash,
                is_unchanged=True,
            )

        try:
            links = web_client.get_content_links()
            raw_entries = []
            pattern = (
                source.xpath.strip() if source.xpath and source.xpath.strip() else None
            )
            from ..builders import EntryBuilder

            job_svc = BackgroundJobService(session=session)
            for link in links:
                if pattern:
                    try:
                        if not re.match(pattern, link):
                            continue
                    except re.error as err:
                        logger.warning(
                            "Invalid re.match pattern '%s' for source %s: %s",
                            pattern,
                            source.id,
                            err,
                        )
                builder = EntryBuilder(session=session)
                allowed, _ = builder.can_build(url=link)
                if allowed:
                    raw_entries.append({"link": link})
                    job_svc.create_single_job(
                        job_name=JOB_LINK_UPDATE_DATA,
                        subject=link,
                        priority=2,
                        enabled=True,
                    )

        except Exception as err:
            logger.warning("Error extracting links for source %s: %s", source.id, err)
            return FetchExtractionResult(
                error=f"Link extraction error: {err}", consume=True
            )

        return FetchExtractionResult(
            raw_entries=raw_entries,
            page_hash=page_hash,
            body_hash=body_hash,
            is_unchanged=False,
            title=_extract_web_title(web_client, source),
        )
