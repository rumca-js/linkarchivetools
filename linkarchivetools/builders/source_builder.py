"""
Source Builder and Validation Pipeline.

Centralized domain service responsible for validating, sanitizing, policy checking,
EntryRules and BlockEntry matching, and instantiating SourcesTable records
prior to database persistence.
"""

import logging
import re
from typing import Any, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..model.definitions import (
    SourceOperationalData,
    SourcesTable,
)
from ..services.backgroundjobs import BackgroundJobService
from ..services.sourceservice import SourceService
from .base_builder import BaseUrlBuilder

logger = logging.getLogger(__name__)


class SourceBuilder(BaseUrlBuilder):
    """
    Builder and validation pipeline for candidate sources.

    Ensures that candidate source URLs pass through the same strict validation pipeline
    as entries:
      1. URL sanitization and normalization (trim whitespace, clean trailing slashes,
         apply HTTPS and non-WWW preferences).
      2. Configuration policy verification (domain-only, IP addresses, Onion/Tor,
         non-domain links), while permitting non-HTTP schemes for EMAIL (IMAP) sources.
      3. EntryRules evaluation (blocking regex/text matching, auto_tag, apply_age_limit).
      4. BlockEntry evaluation (blocking candidate URLs matching any BlockEntry pattern).
      5. De-duplication check against existing SourcesTable rows.
    """

    @staticmethod
    def _is_non_web_source(url: str, source_type: Optional[str] = None) -> bool:
        """
        Determines whether the candidate source uses a non-HTTP transport (e.g. EMAIL/IMAP).
        """
        if (
            source_type
            and str(source_type).strip().upper() == SourceService.SOURCE_TYPE_EMAIL
        ):
            return True
        lowered = (url or "").strip().lower()
        return lowered.startswith("imap://") or lowered.startswith("imaps://")

    def is_duplicate(self, url: str) -> bool:
        """
        Checks whether a candidate source URL already exists in sourcedatamodel.

        :param url: URL to check (will be sanitized prior to lookup)
        :return: True if duplicate found, False otherwise
        """
        cleaned = self.sanitize_url(url)
        raw = (url or "").strip()
        if not cleaned:
            return False
        stmt = (
            select(SourcesTable.id)
            .where((SourcesTable.url == cleaned) | (SourcesTable.url == raw))
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def can_build(
        self,
        url: str,
        source_type: Optional[str] = None,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether a candidate source URL is permissible according to URL validity,
        ConfigurationEntry acceptance policies, EntryRules matching,
        BlockEntry matching, and de-duplication.

        :param url: Candidate source URL string
        :param source_type: Optional source type ('RSS', 'PARSE', 'EMAIL', or None)
        :param check_duplicates: If True, rejects URLs already existing in database
        :param ignore_policy: If True, bypasses ConfigurationEntry accept_* flags
        :param title: Optional source title for text-based rule triggers
        :param description: Optional description for text-based rule triggers
        :return: Tuple of (allowed: bool, rejection_reason: Optional[str])
        """
        raw = (url or "").strip()
        if not raw:
            reason = "URL is empty or undefined."
            self.last_rejection_reason = reason
            return False, reason

        cleaned_url = self.sanitize_url(raw)
        allow_non_web = self._is_non_web_source(cleaned_url, source_type=source_type)

        # 1 & 2. Web URL & Configuration Policy Verification
        policy_reason = self._validate_url_policies(
            cleaned_url,
            ignore_policy=ignore_policy,
            allow_non_web_scheme=allow_non_web,
        )
        if policy_reason:
            self.last_rejection_reason = policy_reason
            return False, policy_reason

        # 3 & 4. EntryRules & BlockEntry Evaluation
        allowed_rules, rule_reason = self.check_rules_and_blocks(
            cleaned_url,
            raw_url=raw,
            title=title,
            description=description,
        )
        if not allowed_rules:
            self.last_rejection_reason = rule_reason
            return False, rule_reason

        # 5. De-duplication Check
        if check_duplicates and self.is_duplicate(cleaned_url):
            reason = f"Duplicate source: URL '{cleaned_url}' already exists."
            self.last_rejection_reason = reason
            return False, reason

        self.last_rejection_reason = None
        return True, None

    def is_source_acceptable(
        self,
        url: str,
        source_type: Optional[str] = None,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Alias and wrapper around can_build(), mirroring EntryBuilder.is_link_acceptable().
        """
        return self.can_build(
            url=url,
            source_type=source_type,
            check_duplicates=check_duplicates,
            ignore_policy=ignore_policy,
            title=title,
            description=description,
        )

    def build_source(
        self,
        url: str,
        title: Optional[str] = None,
        source_type: Optional[str] = SourceService.SOURCE_TYPE_RSS,
        enabled: bool = True,
        auto_add_to_read_later: bool = False,
        auto_tag: Optional[str] = None,
        favicon: Optional[str] = None,
        credentials_id: Optional[int] = None,
        xpath: Optional[str] = None,
        fetch_period: Optional[int] = None,
        category_name: Optional[str] = None,
        subcategory_name: Optional[str] = None,
        language: Optional[str] = None,
        age: Optional[int] = None,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        **kwargs: Any,
    ) -> Optional[SourcesTable]:
        """
        Validates, matches EntryRules/BlockEntry, and instantiates a SourcesTable instance.

        :param url: Raw source feed or endpoint URL
        :param title: Display title (defaults to sanitized URL)
        :param source_type: Source type ('RSS', 'PARSE', 'EMAIL', or None)
        :param enabled: Whether the source is enabled for automatic refreshing
        :param auto_add_to_read_later: Automatically mark extracted entries for read later
        :param auto_tag: Comma-separated tags inherited by extracted entries
        :param favicon: Favicon URL
        :param credentials_id: Foreign key to credentials (for email sources)
        :param xpath: Regex/XPath extraction pattern
        :param fetch_period: Custom refresh interval in seconds
        :param category_name: Optional category label
        :param subcategory_name: Optional subcategory label
        :param language: Language code inherited by extracted entries
        :param age: Age restriction rating (e.g. 18)
        :param check_duplicates: If True, rejects existing source URLs
        :param ignore_policy: If True, bypasses ConfigurationEntry accept_* flags
        :param kwargs: Additional fields passed to SourcesTable
        :return: SourcesTable instance or None if rejected
        """
        allowed, reason = self.can_build(
            url=url,
            source_type=source_type,
            check_duplicates=check_duplicates,
            ignore_policy=ignore_policy,
            title=title,
        )
        if not allowed:
            logger.info("Source candidate '%s' rejected: %s", url, reason)
            return None

        cleaned_url = self.sanitize_url(url)

        # Evaluate matching EntryRules (auto_tag, apply_age_limit)
        matching_rules = self._get_matching_rules(cleaned_url, title=title)
        _, rule_tags, rule_age_limit = self._collect_rule_effects(matching_rules)

        # Merge explicit auto_tag with rule auto_tags (deduplicated, preserving order)
        explicit_tags: List[str] = []
        if auto_tag:
            for tag in re.split(r"[,]+", auto_tag):
                clean_tag = tag.strip().lstrip("#")
                if clean_tag:
                    explicit_tags.append(clean_tag)

        merged_tags: List[str] = []
        seen_tags = set()
        for tag in explicit_tags + rule_tags:
            key = tag.lower()
            if key not in seen_tags:
                seen_tags.add(key)
                merged_tags.append(tag)
        final_auto_tag = ", ".join(merged_tags)

        final_age = max(age or 0, rule_age_limit)

        source = SourcesTable(
            url=cleaned_url,
            title=(title or "").strip() or cleaned_url,
            source_type=source_type,
            enabled=enabled,
            auto_add_to_read_later=auto_add_to_read_later,
            auto_tag=final_auto_tag,
            favicon=favicon,
            credentials_id=credentials_id,
            xpath=xpath,
            fetch_period=fetch_period,
            category_name=category_name,
            subcategory_name=subcategory_name,
            language=language,
            age=final_age,
            **kwargs,
        )
        return source

    def build_and_save(
        self,
        url: str,
        title: Optional[str] = None,
        source_type: Optional[str] = SourceService.SOURCE_TYPE_RSS,
        enabled: bool = True,
        auto_add_to_read_later: bool = False,
        auto_tag: Optional[str] = None,
        favicon: Optional[str] = None,
        credentials_id: Optional[int] = None,
        xpath: Optional[str] = None,
        fetch_period: Optional[int] = None,
        category_name: Optional[str] = None,
        subcategory_name: Optional[str] = None,
        language: Optional[str] = None,
        age: Optional[int] = None,
        commit: bool = True,
        check_duplicates: bool = True,
        ignore_policy: bool = False,
        enqueue_fetch_job: bool = False,
        **kwargs: Any,
    ) -> Optional[SourcesTable]:
        """
        Builds, persists to database, and initializes SourceOperationalData for the source.

        :param commit: If True, commits the transaction immediately; if False, flushes
        :param enqueue_fetch_job: If True, enqueues 'process-source' background job
        :return: Created SourcesTable instance or None if rejected
        """
        source = self.build_source(
            url=url,
            title=title,
            source_type=source_type,
            enabled=enabled,
            auto_add_to_read_later=auto_add_to_read_later,
            auto_tag=auto_tag,
            favicon=favicon,
            credentials_id=credentials_id,
            xpath=xpath,
            fetch_period=fetch_period,
            category_name=category_name,
            subcategory_name=subcategory_name,
            language=language,
            age=age,
            check_duplicates=check_duplicates,
            ignore_policy=ignore_policy,
            **kwargs,
        )
        if source is None:
            return None

        try:
            self.session.add(source)
            self.session.flush()

            op_data = SourceOperationalData(
                source_id=source.id,
                consecutive_errors=0,
                number_of_entries=0,
            )
            self.session.add(op_data)
            self.session.flush()

            if enqueue_fetch_job:
                job_service = BackgroundJobService(session=self.session)
                job_service.create_single_job(
                    job_name="process-source",
                    subject=str(source.id),
                    priority=1,
                    enabled=True,
                )
                self.session.flush()

            if commit:
                self.session.commit()

            return source
        except Exception as err:
            self.session.rollback()
            err_msg = f"Database error: {err}"
            self.last_rejection_reason = err_msg
            logger.error("Failed to persist source '%s': %s", url, err)
            return None

    @classmethod
    def create(
        cls,
        url: str,
        session: Session,
        **kwargs: Any,
    ) -> Optional[SourcesTable]:
        """
        Convenience factory method to build and persist a source.

        :param url: URL of the source
        :param session: Active SQLAlchemy session
        :param kwargs: Additional builder arguments
        :return: Created SourcesTable instance or None
        """
        builder = cls(session=session)
        return builder.build_and_save(url=url, **kwargs)
