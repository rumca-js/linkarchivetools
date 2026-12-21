"""
Shared Base Builder and Validation Pipeline.

Provides URL sanitization, ConfigurationEntry link acceptance checks,
EntryRules regex/text matching, and BlockEntry pattern matching shared
between EntryBuilder and SourceBuilder.
"""

import logging
import re
from typing import Any, List, Optional, Tuple

from sqlalchemy.orm import Session
import webtoolkit

from ..model.definitions import (
    BlockEntry,
    ConfigurationEntry,
    EntryRules,
    SourcesTable,
)
from ..services.blocklist import BlockEntryService
from ..services.configurationentry import ConfigurationEntryService
from ..services.entryrules import EntryRulesService

logger = logging.getLogger(__name__)


class BaseUrlBuilder:
    """
    Base class encapsulating shared URL sanitization, configuration policy checks,
    EntryRules evaluation, and BlockEntry matching.
    """

    def __init__(
        self,
        session: Session,
        config: Optional[ConfigurationEntry] = None,
    ) -> None:
        """
        Initializes the builder.

        :param session: Active SQLAlchemy database session
        :param config: Optional ConfigurationEntry instance for link acceptance policies
        """
        if session is None:
            raise ValueError("A SQLAlchemy session is required")
        self._session = session
        self._config = config
        self._config_service = ConfigurationEntryService(session=session)
        self._rules_service = EntryRulesService(session=session)
        self._block_service = BlockEntryService(session=session)
        self.last_rejection_reason: Optional[str] = None

    @property
    def session(self) -> Session:
        """Returns the active SQLAlchemy session."""
        return self._session

    @property
    def config(self) -> ConfigurationEntry:
        """Returns the cached or queried active ConfigurationEntry."""
        if self._config is None:
            self._config = self._config_service.get()
        return self._config

    def _get_config_bool(self, key: str, default: bool = False) -> bool:
        """
        Safely retrieves a boolean policy flag from the active configuration.

        :param key: Attribute name on ConfigurationEntry
        :param default: Fallback value if attribute is None or unset
        :return: Boolean value of the flag
        """
        if self.config is not None:
            val = getattr(self.config, key, None)
            if val is not None:
                return bool(val)
        return default

    def sanitize_url(self, raw_url: Any) -> str:
        """
        Cleans and normalizes a candidate URL:
        - Strips leading and trailing whitespace.
        - Prepends HTTP/HTTPS scheme if missing.
        - Applies prefer_https_links (upgrades http:// to https://, except for Tor .onion).
        - Applies prefer_non_www_links (removes leading www.).
        - Cleans URL paths and superfluous trailing slashes using webtoolkit.UrlLocation.

        :param raw_url: Raw URL string or UrlLocation instance
        :return: Sanitized canonical URL string
        """
        if raw_url is None:
            return ""
        if hasattr(raw_url, "url"):
            url = str(raw_url.url or "").strip()
        else:
            url = str(raw_url).strip()
        if not url:
            return ""

        prefer_https = self._get_config_bool("prefer_https_links", default=False)
        prefer_non_www = self._get_config_bool("prefer_non_www_links", default=False)

        # Prepend scheme if missing or protocol-relative
        if url.startswith("//"):
            scheme = "https:" if prefer_https else "http:"
            url = f"{scheme}{url}"
        elif not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            scheme = "https://" if prefer_https else "http://"
            url = f"{scheme}{url}"

        # Prefer HTTPS link upgrade (preserve plain http for onion addresses)
        is_onion = url.lower().endswith(".onion") or ".onion/" in url.lower()
        if prefer_https and url.lower().startswith("http://") and not is_onion:
            url = "https://" + url[7:]

        # Prefer non-WWW link stripping
        if prefer_non_www:
            url = re.sub(r"^(https?://)www\.", r"\1", url, flags=re.IGNORECASE)

        # Use webtoolkit.UrlLocation for canonical path cleaning
        cleaned = webtoolkit.UrlLocation(url).get_clean()
        if cleaned:
            return str(cleaned.url if hasattr(cleaned, "url") else cleaned)
        return url

    def _get_matching_rules(
        self,
        url: str,
        source: Optional[SourcesTable] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> List[EntryRules]:
        """
        Queries enabled EntryRules ordered by priority and returns rules matching the URL or text.

        :param url: Sanitized candidate URL
        :param source: Optional source to evaluate source_id scoping
        :param title: Optional candidate title for trigger_text matching
        :param description: Optional candidate description for trigger_text matching
        :return: List of matching EntryRules instances
        """
        try:
            rules = self._rules_service.list_rules(
                enabled_only=True, order_by="priority"
            )
        except Exception as err:
            logger.warning("Error querying entry rules: %s", err)
            return []

        source_id = source.id if source else None
        matching: List[EntryRules] = []

        for rule in rules:
            # Source scoping check
            if rule.source_id is not None:
                if source_id is None or rule.source_id != source_id:
                    continue

            rule_matched = False

            # URL regex matching (supports comma-separated regex patterns)
            if rule.trigger_rule_url:
                if EntryRulesService.match_url_patterns(rule.trigger_rule_url, url):
                    rule_matched = True

            # Optional trigger_text matching (supports comma-separated terms)
            if not rule_matched and rule.trigger_text:
                full_text = f"{title or ''} {description or ''}"
                patterns = [
                    p.strip() for p in rule.trigger_text.split(",") if p.strip()
                ]
                for pattern in patterns:
                    if pattern.lower() in full_text.lower():
                        rule_matched = True
                        break

            if rule_matched:
                matching.append(rule)

        return matching

    def _get_matching_block_entry(
        self,
        cleaned_url: str,
        raw_url: Optional[str] = None,
    ) -> Optional[BlockEntry]:
        """
        Queries BlockEntry table to check whether any BlockEntry.url matches any part of the candidate link.

        :param cleaned_url: Sanitized candidate URL
        :param raw_url: Optional raw candidate URL prior to sanitization
        :return: Matching BlockEntry instance or None
        """
        try:
            return self._block_service.get_matching_entry(cleaned_url, raw_url=raw_url)
        except Exception as err:
            logger.warning("Error querying block entries: %s", err)
            return None

    def _validate_url_policies(
        self,
        cleaned_url: str,
        status_code: int = 200,
        ignore_policy: bool = False,
        allow_non_web_scheme: bool = False,
    ) -> Optional[str]:
        """
        Validates URL scheme and ConfigurationEntry accept_* policies.

        :param cleaned_url: Sanitized candidate URL
        :param status_code: HTTP status code for dead link checks
        :param ignore_policy: If True, skips ConfigurationEntry accept_* flags
        :param allow_non_web_scheme: If True, permits non-HTTP(S) schemes (e.g., IMAP URLs)
        :return: Rejection reason string if rejected, else None
        """
        if allow_non_web_scheme:
            return None

        loc = webtoolkit.UrlLocation(cleaned_url)
        is_onion = loc.is_onion()
        is_web = loc.is_web_link()

        if not is_web and not is_onion:
            if not self._get_config_bool("accept_unknown_links", default=False):
                return (
                    "Invalid URL scheme: only web protocols (HTTP/HTTPS) are supported."
                )

        if ignore_policy:
            return None

        if is_onion and not self._get_config_bool("accept_onion_links", default=False):
            return "Tor/Onion links are not accepted by current configuration."

        if loc.is_ip() and not self._get_config_bool("accept_ip_links", default=True):
            return "IP address links are not accepted by current configuration."

        if loc.is_domain() and not self._get_config_bool(
            "accept_domain_links", default=True
        ):
            return "Domain links are not accepted by current configuration."

        if not loc.is_domain() and not self._get_config_bool(
            "accept_non_domain_links", default=True
        ):
            return "Non domain links are not accepted by current configuration."

        if status_code >= 400 and not self._get_config_bool(
            "accept_dead_links", default=False
        ):
            return f"Dead links (status {status_code}) are not accepted by current configuration."

        return None

    def check_rules_and_blocks(
        self,
        cleaned_url: str,
        raw_url: Optional[str] = None,
        source: Optional[SourcesTable] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Checks whether a candidate URL is blocked by EntryRules or BlockEntry patterns.

        :param cleaned_url: Sanitized candidate URL
        :param raw_url: Optional raw candidate URL prior to sanitization
        :param source: Optional source for rule scoping
        :param title: Optional candidate title for trigger_text matching
        :param description: Optional candidate description for trigger_text matching
        :return: Tuple of (allowed: bool, rejection_reason: Optional[str])
        """
        matching_rules = self._get_matching_rules(
            cleaned_url, source=source, title=title, description=description
        )
        for rule in matching_rules:
            if rule.block:
                return False, f"URL blocked by entry rule '{rule.rule_name}'."

        if raw_url and raw_url != cleaned_url:
            raw_matching_rules = self._get_matching_rules(
                raw_url, source=source, title=title, description=description
            )
            for rule in raw_matching_rules:
                if rule.block:
                    return False, f"URL blocked by entry rule '{rule.rule_name}'."

        matching_block = self._get_matching_block_entry(cleaned_url, raw_url=raw_url)
        if matching_block:
            return False, f"URL blocked by block entry '{matching_block.url}'."

        return True, None

    @staticmethod
    def _collect_rule_effects(
        matching_rules: List[EntryRules],
    ) -> Tuple[bool, List[str], int]:
        """
        Extracts trust flag, auto-tags, and max age limit from matching EntryRules.

        :param matching_rules: List of matching EntryRules records
        :return: Tuple of (trusted: bool, rule_tags: List[str], rule_age_limit: int)
        """
        trusted = False
        rule_tags: List[str] = []
        rule_age_limit = 0

        for rule in matching_rules:
            if rule.trust:
                trusted = True
            if rule.auto_tag:
                for tag in re.split(r"[,\s]+", rule.auto_tag):
                    clean_tag = tag.strip().lstrip("#")
                    if clean_tag:
                        rule_tags.append(clean_tag)
            if rule.apply_age_limit and rule.apply_age_limit > rule_age_limit:
                rule_age_limit = rule.apply_age_limit

        return trusted, rule_tags, rule_age_limit
