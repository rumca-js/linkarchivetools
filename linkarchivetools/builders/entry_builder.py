"""
Entry Builder and Validation Pipeline.

Centralized domain service responsible for validating, sanitizing, policy checking,
rule-matching, inheriting source attributes, and instantiating LinkDataModel records
prior to database persistence.
"""

from datetime import datetime, timezone
import logging
import re
from typing import Any, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..model.definitions import (
    EntryCompactedTags,
    LinkDataModel,
    ReadLater,
    SourcesTable,
)
from ..services.backgroundjobs import BackgroundJobService
from .base_builder import BaseUrlBuilder

logger = logging.getLogger(__name__)


class EntryBuilder(BaseUrlBuilder):
    """
    Builder and validation pipeline for candidate web entries.

    Ensures that raw candidate URLs from background workers, feeds, jobs,
    or manual user forms pass through a strict validation pipeline:
      1. URL sanitization and normalization (trim whitespace, clean trailing slashes,
         apply HTTPS and non-WWW preferences).
      2. Configuration policy verification (domain-only, IP addresses, Onion/Tor,
         dead links, non-domain links).
      3. EntryRules regex evaluation (blocking, trusting, auto-tagging, age restrictions).
      4. BlockEntry evaluation (blocking candidate URLs matching any BlockEntry pattern).
      5. Source property inheritance (language, age, auto-tags, favicon fallback).
      6. De-duplication check against existing LinkDataModel rows.
    """

    def is_duplicate(self, url: str) -> bool:
        """
        Checks whether a candidate URL already exists in the linkdatamodel table.

        :param url: URL to check (will be sanitized prior to lookup)
        :return: True if duplicate found, False otherwise
        """
        cleaned = self.sanitize_url(url)
        raw = (url or "").strip()
        if not cleaned:
            return False
        stmt = (
            select(LinkDataModel.id)
            .where((LinkDataModel.link == cleaned) | (LinkDataModel.link == raw))
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def can_build(
        self,
        url: str,
        source: Optional[SourcesTable] = None,
        status_code: int = 200,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether a candidate URL is permissible according to URL validity,
        ConfigurationEntry acceptance policies, EntryRules regex matching,
        BlockEntry substring matching, and de-duplication.

        :param url: Candidate URL string
        :param source: Optional originating SourcesTable source
        :param status_code: HTTP response status code for dead link evaluation
        :param check_duplicates: If True, rejects URLs already existing in database
        :param ignore_policy: If True, bypasses ConfigurationEntry accept_* flags (for explicit overrides)
        :param title: Optional candidate title for text-based rule triggers
        :param description: Optional candidate description for text-based rule triggers
        :return: Tuple of (allowed: bool, rejection_reason: Optional[str])
        """
        raw = (url or "").strip()
        if not raw:
            reason = "URL is empty or undefined."
            self.last_rejection_reason = reason
            return False, reason

        cleaned_url = self.sanitize_url(raw)

        # 1 & 2. Basic Web URL validation & Configuration Policy Verification
        policy_reason = self._validate_url_policies(
            cleaned_url,
            status_code=status_code,
            ignore_policy=ignore_policy,
        )
        if policy_reason:
            self.last_rejection_reason = policy_reason
            return False, policy_reason

        # 3 & 4. EntryRules & BlockEntry Evaluation
        allowed_rules, rule_reason = self.check_rules_and_blocks(
            cleaned_url,
            raw_url=raw,
            source=source,
            title=title,
            description=description,
        )
        if not allowed_rules:
            self.last_rejection_reason = rule_reason
            return False, rule_reason

        # 5. De-duplication Check
        if check_duplicates and self.is_duplicate(cleaned_url):
            reason = f"Duplicate entry: URL '{cleaned_url}' already exists."
            self.last_rejection_reason = reason
            return False, reason

        self.last_rejection_reason = None
        return True, None

    def is_link_acceptable(
        self,
        url: str,
        source: Optional[SourcesTable] = None,
        status_code: int = 200,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether a candidate link is acceptable according to URL validity,
        configuration policies, EntryRules regex matching, BlockEntry matching,
        and de-duplication.

        Alias and wrapper around can_build().

        :param url: Candidate URL string
        :param source: Optional parent source
        :param status_code: HTTP response status code
        :param check_duplicates: If True, rejects URLs already existing in database
        :param ignore_policy: If True, bypasses ConfigurationEntry accept_* flags
        :param title: Optional candidate title for text-based rule triggers
        :param description: Optional candidate description for text-based rule triggers
        :return: Tuple of (acceptable: bool, rejection_reason: Optional[str])
        """
        return self.can_build(
            url=url,
            source=source,
            status_code=status_code,
            check_duplicates=check_duplicates,
            ignore_policy=ignore_policy,
            title=title,
            description=description,
        )

    def build_entry(
        self,
        link: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        source: Optional[SourcesTable] = None,
        thumbnail: Optional[str] = None,
        author: Optional[str] = None,
        album: Optional[str] = None,
        language: Optional[str] = None,
        age: Optional[int] = None,
        date_published: Optional[datetime] = None,
        status_code: int = 200,
        tags: Optional[List[str]] = None,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        **kwargs: Any,
    ) -> Tuple[Optional[LinkDataModel], List[str]]:
        """
        Validates, applies source inheritance, matches rules, and instantiates a LinkDataModel instance
        along with its resolved tag list.

        :param link: Raw candidate web link
        :param title: Page or media title
        :param description: Summary or article description
        :param source: Optional parent SourcesTable row
        :param thumbnail: Thumbnail image URL
        :param author: Author, artist, or channel
        :param album: Album name
        :param language: Language code
        :param age: Age restriction rating (e.g. 18)
        :param date_published: Publication timestamp
        :param status_code: HTTP status code
        :param tags: Explicit tags to attach
        :param check_duplicates: If True, rejects existing links
        :param ignore_policy: If True, bypasses ConfigurationEntry accept_* flags
        :param kwargs: Additional fields passed to LinkDataModel
        :return: Tuple of (LinkDataModel instance or None, resolved list of tag strings)
        """
        allowed, reason = self.can_build(
            link,
            source=source,
            status_code=status_code,
            check_duplicates=check_duplicates,
            ignore_policy=ignore_policy,
            title=title,
            description=description,
        )
        if not allowed:
            logger.info("Entry candidate '%s' rejected: %s", link, reason)
            return None, []

        cleaned_url = self.sanitize_url(link)
        now_utc = datetime.now(timezone.utc)

        # 1. Evaluate matching EntryRules
        matching_rules = self._get_matching_rules(
            cleaned_url, source=source, title=title, description=description
        )
        trusted, rule_tags, rule_age_limit = self._collect_rule_effects(matching_rules)
        manual_status_code = 200 if trusted else status_code

        # 2. Source Property Inheritance
        final_source_url = source.url if source else kwargs.pop("source_url", None)
        final_source_id = source.id if source else kwargs.pop("source_id", None)
        final_language = language or (source.language if source else None) or ""
        final_thumbnail = thumbnail or (source.favicon if source else None) or None

        source_age = source.age if source and source.age else 0
        candidate_age = age or 0
        final_age = max(candidate_age, source_age, rule_age_limit)

        source_tags: List[str] = []
        if source and source.auto_tag:
            for t in re.split(r"[,]+", source.auto_tag):
                clean_t = t.strip().lstrip("#")
                if clean_t:
                    source_tags.append(clean_t)

        # 3. Tag Merging and De-duplication
        all_tags = (tags or []) + source_tags + rule_tags
        resolved_tags = sorted(
            list({t.strip().lstrip("#").lower() for t in all_tags if t.strip()})
        )

        # Resolve publication date
        resolved_date_published = date_published
        if isinstance(resolved_date_published, str) and resolved_date_published.strip():
            try:
                resolved_date_published = datetime.fromisoformat(
                    resolved_date_published
                )
            except Exception:
                try:
                    from email.utils import parsedate_to_datetime

                    resolved_date_published = parsedate_to_datetime(
                        resolved_date_published
                    )
                except Exception:
                    resolved_date_published = None
        if not resolved_date_published:
            resolved_date_published = now_utc

        # 4. LinkDataModel Instantiation
        bookmarked = kwargs.pop("bookmarked", False)
        permanent = kwargs.pop("permanent", False)

        entry = LinkDataModel(
            link=cleaned_url,
            source_url=final_source_url,
            source_id=final_source_id,
            title=title or cleaned_url,
            description=description or "",
            thumbnail=final_thumbnail,
            author=author or "",
            album=album or "",
            language=final_language,
            age=final_age,
            date_published=resolved_date_published,
            date_created=now_utc,
            date_update_last=now_utc,
            status_code=status_code,
            manual_status_code=manual_status_code,
            bookmarked=bookmarked,
            permanent=permanent,
            contents_type=0,
            page_rating_contents=0,
            page_rating_votes=0,
            page_rating_visits=0,
            page_rating=0,
            **kwargs,
        )

        return entry, resolved_tags

    def build_and_save(
        self,
        link: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        source: Optional[SourcesTable] = None,
        thumbnail: Optional[str] = None,
        author: Optional[str] = None,
        album: Optional[str] = None,
        language: Optional[str] = None,
        age: Optional[int] = None,
        date_published: Optional[datetime] = None,
        status_code: int = 200,
        tags: Optional[List[str]] = None,
        commit: bool = True,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        enqueue_update_job: bool = False,
        **kwargs: Any,
    ) -> Optional[LinkDataModel]:
        """
        Builds, persists to database, and associates tags with the newly created entry.

        :param link: Raw candidate web link
        :param title: Page or media title
        :param description: Summary or article description
        :param source: Optional parent SourcesTable row
        :param thumbnail: Thumbnail image URL
        :param author: Author, artist, or channel
        :param album: Album name
        :param language: Language code
        :param age: Age restriction rating (e.g. 18)
        :param date_published: Publication timestamp
        :param status_code: HTTP status code
        :param tags: Explicit tags to attach
        :param commit: If True, commits the transaction immediately; if False, flushes
        :param check_duplicates: If True, rejects existing links
        :param ignore_policy: If True, bypasses ConfigurationEntry accept_* flags
        :param enqueue_update_job: If True, enqueues 'link-update-data' background job
        :param kwargs: Additional fields passed to LinkDataModel
        :return: Created LinkDataModel instance or None if rejected
        """
        entry, resolved_tags = self.build_entry(
            link=link,
            title=title,
            description=description,
            source=source,
            thumbnail=thumbnail,
            author=author,
            album=album,
            language=language,
            age=age,
            date_published=date_published,
            status_code=status_code,
            tags=tags,
            check_duplicates=check_duplicates,
            ignore_policy=ignore_policy,
            **kwargs,
        )

        if entry is None:
            return None

        try:
            self.session.add(entry)
            self.session.flush()

            # Persist associated tags
            if resolved_tags:
                for tag_str in resolved_tags:
                    self.session.add(EntryCompactedTags(entry_id=entry.id, tag=tag_str))
                self.session.flush()

            # Handle auto_add_to_read_later from source
            if source and getattr(source, "auto_add_to_read_later", False):
                self.session.add(ReadLater(entry_id=entry.id, user_id=1))
                self.session.flush()

            # Enqueue link-update-data job (when added by user or explicitly requested)
            if enqueue_update_job:
                job_service = BackgroundJobService(session=self.session)
                job_service.create_single_job(
                    job_name="link-update-data",
                    subject=str(entry.id),
                    priority=2,
                    enabled=True,
                )
                self.session.flush()

            if commit:
                self.session.commit()

            return entry
        except Exception as err:
            self.session.rollback()
            err_msg = f"Database error: {err}"
            self.last_rejection_reason = err_msg
            logger.error("Failed to persist entry '%s': %s", link, err)
            return None

    @classmethod
    def create(
        cls,
        link: str,
        session: Session,
        **kwargs: Any,
    ) -> Optional[LinkDataModel]:
        """
        Convenience factory method to build and persist an entry.

        :param link: URL of the entry
        :param session: Active SQLAlchemy session
        :param kwargs: Additional builder arguments
        :return: Created LinkDataModel instance or None
        """
        builder = cls(session=session)
        return builder.build_and_save(link=link, **kwargs)


# Specification and architectural alias for backwards-compatibility
EntryLinkBuilder = EntryBuilder
