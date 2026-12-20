"""Cross-table URL sanitization and link-acceptance policy evaluation.

Combines ``ConfigurationEntryService``, ``EntryRulesService``, and
``BlockEntryService`` to determine whether a candidate link can be added to the
database and what rule effects apply.
"""

from dataclasses import dataclass, field
import re
from typing import Any, List, Optional, Tuple

from sqlalchemy.orm import Session
import webtoolkit

from .blocklist import BlockEntryService
from .configurationentry import ConfigurationEntryService
from ..model.definitions import BlockEntry, ConfigurationEntry, EntryRules, SourcesTable
from .entryrules import EntryRulesService


@dataclass
class LinkEvaluationResult:
    """Structured outcome of evaluating a candidate URL against policies and rules."""

    allowed: bool
    rejection_reason: Optional[str] = None
    cleaned_url: str = ""
    matching_rules: List[EntryRules] = field(default_factory=list)
    matching_block_entries: List[BlockEntry] = field(default_factory=list)
    is_trusted: bool = False
    auto_tags: List[str] = field(default_factory=list)
    age_limit: int = 0


class LinkPolicyService:
    """Evaluates whether a candidate URL can be added using config, entry rules, and blocklists."""

    def __init__(
        self,
        session: Session,
        config: Optional[ConfigurationEntry] = None,
    ) -> None:
        self.session = session
        self._config = config
        self._config_service = ConfigurationEntryService(session=session)
        self._rules_service = EntryRulesService(session=session)
        self._block_service = BlockEntryService(session=session)

    @property
    def config(self) -> ConfigurationEntry:
        """Return the cached or active singleton ConfigurationEntry."""
        if self._config is None:
            self._config = self._config_service.get()
        return self._config

    def _get_config_bool(self, key: str, default: bool = False) -> bool:
        val = getattr(self.config, key, None)
        if val is not None:
            return bool(val)
        return default

    def sanitize_url(self, raw_url: Any) -> str:
        """Clean and normalize a candidate URL using ConfigurationEntry preferences."""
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

        if url.startswith("//"):
            scheme = "https:" if prefer_https else "http:"
            url = f"{scheme}{url}"
        elif not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            scheme = "https://" if prefer_https else "http://"
            url = f"{scheme}{url}"

        is_onion = url.lower().endswith(".onion") or ".onion/" in url.lower()
        if prefer_https and url.lower().startswith("http://") and not is_onion:
            url = "https://" + url[7:]

        if prefer_non_www:
            url = re.sub(r"^(https?://)www\.", r"\1", url, flags=re.IGNORECASE)

        cleaned = webtoolkit.UrlLocation(url).get_clean()
        if cleaned:
            return str(cleaned.url if hasattr(cleaned, "url") else cleaned)
        return url

    def _validate_url_policies(
        self,
        cleaned_url: str,
        status_code: int = 200,
        ignore_policy: bool = False,
        allow_non_web_scheme: bool = False,
    ) -> Optional[str]:
        """Validate URL scheme and ConfigurationEntry accept_* flags."""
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

    def evaluate_url(
        self,
        url: Any,
        *,
        raw_url: Optional[str] = None,
        source: Optional[SourcesTable] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status_code: int = 200,
        ignore_policy: bool = False,
        allow_non_web_scheme: bool = False,
    ) -> LinkEvaluationResult:
        """Evaluate ``url`` against ConfigurationEntry, EntryRules, and BlockEntry."""
        raw_source = (
            raw_url
            if raw_url is not None
            else (url.url if hasattr(url, "url") else url)
        )
        raw = str(raw_source or "").strip()
        cleaned_url = self.sanitize_url(url) or raw

        if not cleaned_url:
            return LinkEvaluationResult(
                allowed=False,
                rejection_reason="URL is empty.",
                cleaned_url="",
            )

        policy_reason = self._validate_url_policies(
            cleaned_url,
            status_code=status_code,
            ignore_policy=ignore_policy,
            allow_non_web_scheme=allow_non_web_scheme,
        )

        matching_rules = self._rules_service.get_matching_rules(
            cleaned_url,
            source=source,
            title=title,
            description=description,
            raw_url=raw,
        )
        is_trusted, auto_tags, age_limit = EntryRulesService.collect_rule_effects(
            matching_rules
        )
        matching_blocks = self._block_service.get_matching_entries(
            cleaned_url,
            raw_url=raw,
        )

        rejection_reason = policy_reason
        if rejection_reason is None:
            for rule in matching_rules:
                if rule.block:
                    rejection_reason = f"URL blocked by entry rule '{rule.rule_name}'."
                    break
        if rejection_reason is None and matching_blocks:
            rejection_reason = f"URL blocked by block entry '{matching_blocks[0].url}'."

        return LinkEvaluationResult(
            allowed=rejection_reason is None,
            rejection_reason=rejection_reason,
            cleaned_url=cleaned_url,
            matching_rules=matching_rules,
            matching_block_entries=matching_blocks,
            is_trusted=is_trusted,
            auto_tags=auto_tags,
            age_limit=age_limit,
        )

    def can_add_url(self, url: Any, **kwargs: Any) -> Tuple[bool, Optional[str]]:
        """Return ``(allowed, rejection_reason)`` for ``url``."""
        result = self.evaluate_url(url, **kwargs)
        return result.allowed, result.rejection_reason
