"""Entry rules service and URL/text matching behavior.

EntryRules define automated evaluation policies applied to candidate links and
entries, ordered by ascending ``priority`` (then ``id``):

- ``enabled``: Inactive rules are ignored during matching.
- ``source_id``: When set, the rule applies only when a matching ``source`` is
  provided; source-scoped rules do not match when ``source`` is ``None``.
- ``trigger_rule_url``: Comma-separated regex patterns tested
  case-insensitively against candidate URLs (invalid regexes are logged and
  skipped).
- ``trigger_text``: Comma-separated terms matched case-insensitively as
  substrings against candidate title and description.
- Actions: ``block`` rejects the link, ``trust`` marks it trusted,
  ``auto_tag`` attaches tags, and ``apply_age_limit`` enforces a minimum age
  threshold (highest matching limit wins).
"""

import logging
import re
from typing import Any, List, Optional, Tuple
from sqlalchemy import select

from ..model.definitions import EntryRules, SourcesTable
from .ormservice import OrmService

logger = logging.getLogger(__name__)


def read_line_things(input_text):
    sources = [line.strip() for line in input_text.splitlines() if line.strip()]

    sources = set(sources)
    sources = list(sources)

    return sources


class EntryRulesService(OrmService):
    model_class = EntryRules

    @staticmethod
    def match_url_patterns(
        pattern_str: Optional[str], url: Optional[str]
    ) -> Optional[str]:
        """Return the first comma-separated regex pattern matching ``url`` (case-insensitive)."""
        if not pattern_str or not url:
            return None

        patterns = [p.strip() for p in pattern_str.split(",") if p.strip()]
        for pattern in patterns:
            try:
                if re.search(pattern, url, re.IGNORECASE):
                    return pattern
            except re.error as err:
                logger.warning("Invalid regex pattern '%s': %s", pattern, err)
        return None

    @staticmethod
    def _match_trigger_text(
        trigger_text: Optional[str],
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> bool:
        """Return True if any comma-separated term in ``trigger_text`` appears in title/description."""
        if not trigger_text or not trigger_text.strip():
            return False

        full_text = f"{title or ''} {description or ''}".lower()
        if not full_text.strip():
            return False

        terms = [t.strip().lower() for t in trigger_text.split(",") if t.strip()]
        return any(term in full_text for term in terms)

    def is_url_blocked(self, url, source=None) -> bool:
        rules = self.get_rules_for(url=url, source=source)
        for rule in rules:
            if rule.block:
                return True
        return False

    def is_entry_rule_triggered(
        self,
        rule_row,
        url,
        source=None,
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> bool:
        if not rule_row.enabled:
            return False

        if rule_row.source_id is not None:
            if source is None or rule_row.source_id != source.id:
                return False

        if self.match_url_patterns(rule_row.trigger_rule_url, url):
            return True

        if self._match_trigger_text(
            rule_row.trigger_text, title=title, description=description
        ):
            return True

        return False

    def is_url_match(self, rule_pattern, url):
        if not rule_pattern or not url:
            return None
        try:
            return re.search(rule_pattern, url, re.IGNORECASE)
        except re.error as err:
            logger.warning("Invalid regex pattern '%s': %s", rule_pattern, err)
            return None

    def get_matching_rules(
        self,
        url: str,
        source: Optional[SourcesTable] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        raw_url: Optional[str] = None,
    ) -> List[EntryRules]:
        """Return enabled rules ordered by priority that match ``url``, ``raw_url``, or text."""
        rules = self.list_rules(enabled_only=True, order_by="priority")
        matching: List[EntryRules] = []

        for rule_row in rules:
            matched = self.is_entry_rule_triggered(
                rule_row,
                url=url,
                source=source,
                title=title,
                description=description,
            )
            if not matched and raw_url and raw_url != url:
                matched = self.is_entry_rule_triggered(
                    rule_row,
                    url=raw_url,
                    source=source,
                    title=title,
                    description=description,
                )
            if matched:
                matching.append(rule_row)

        return matching

    @staticmethod
    def collect_rule_effects(
        matching_rules: List[EntryRules],
    ) -> Tuple[bool, List[str], int]:
        """Aggregate trust flag, deduplicated auto-tags, and max age limit from rules."""
        is_trusted = False
        auto_tags: List[str] = []
        age_limit = 0

        for rule in matching_rules:
            if rule.trust:
                is_trusted = True
            if rule.auto_tag:
                for tag in re.split(r"[,\s]+", rule.auto_tag):
                    clean_tag = tag.strip().lstrip("#")
                    if clean_tag and clean_tag not in auto_tags:
                        auto_tags.append(clean_tag)
            if rule.apply_age_limit and rule.apply_age_limit > age_limit:
                age_limit = int(rule.apply_age_limit)

        return is_trusted, auto_tags, age_limit

    def get_rules_for(self, url=None, entry=None, source=None):
        result = []
        seen_ids = set()

        rules = self.list_rules(enabled_only=True, order_by="priority")
        for rule_row in rules:
            matched = False
            if entry and self.is_entry_rule_triggered(
                rule_row,
                url=entry.get("link") if isinstance(entry, dict) else entry.link,
                source=source,
                title=(
                    entry.get("title")
                    if isinstance(entry, dict)
                    else getattr(entry, "title", None)
                ),
                description=(
                    entry.get("description")
                    if isinstance(entry, dict)
                    else getattr(entry, "description", None)
                ),
            ):
                matched = True
            if (
                not matched
                and url
                and self.is_entry_rule_triggered(rule_row, url=url, source=source)
            ):
                matched = True

            if matched and rule_row.id not in seen_ids:
                seen_ids.add(rule_row.id)
                result.append(rule_row)

        return result

    def add_entry_rule(
        self,
        entry_rule_url,
        block=True,
        trust=False,
        properties=None,
        name=None,
        source_id=None,
    ):
        existing = self.session.scalar(
            select(EntryRules)
            .where(EntryRules.trigger_rule_url == entry_rule_url)
            .limit(1)
        )

        if not existing:
            data = dict(properties) if properties else {}

            data["trigger_rule_url"] = entry_rule_url
            data["rule_name"] = name if name else entry_rule_url
            data.setdefault("enabled", True)
            data.setdefault("priority", 0)
            data.setdefault("trigger_text", "")
            data.setdefault("trigger_text_hits", 0)
            data.setdefault("trigger_text_fields", "")
            data["block"] = block
            data["trust"] = trust
            data.setdefault("auto_tag", "")
            data.setdefault("apply_age_limit", 0)
            data.setdefault("browser_id", 0)
            data.setdefault("script", "")
            if source_id:
                data["source_id"] = source_id

            rule = EntryRules(**data)
            self.session.add(rule)
            self._finish_write()
            return rule.id

    def add_entry_rules(self, raw_input):
        entry_rule_urls = read_line_things(raw_input)
        for entry_rule_url in entry_rule_urls:
            self.add_entry_rule(entry_rule_url)

    def set_entry_rules(self, raw_input):
        self.truncate()

        self.add_entry_rules(raw_input)

    def list_rules(
        self,
        enabled_only: bool = False,
        order_by: str = "priority",
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[EntryRules]:
        """List configured entry rules with optional filtering, sorting, and pagination."""
        stmt = select(EntryRules)
        if enabled_only:
            stmt = stmt.where(EntryRules.enabled == True)

        if order_by == "name":
            stmt = stmt.order_by(EntryRules.rule_name.asc(), EntryRules.id.asc())
        elif order_by == "id":
            stmt = stmt.order_by(EntryRules.id.asc())
        else:
            stmt = stmt.order_by(EntryRules.priority.asc(), EntryRules.id.asc())

        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        return list(self.session.scalars(stmt).all())

    def update_rule(self, rule_id: int, **kwargs: Any) -> Optional[EntryRules]:
        """Update fields on an existing entry rule and flush/commit via ``_finish_write``."""
        rule = self.get(rule_id)
        if not rule:
            return None

        for key, value in kwargs.items():
            if hasattr(rule, key):
                setattr(rule, key, value)

        self._finish_write()
        return rule

    def delete_rule(self, rule_id: int) -> bool:
        """Delete an entry rule by ID; return False if not found."""
        rule = self.get(rule_id)
        if not rule:
            return False

        self.session.delete(rule)
        self._finish_write()
        return True

    def toggle_rule(self, rule_id: int) -> Optional[bool]:
        """Toggle ``enabled`` on an entry rule and return the new state, or None if missing."""
        rule = self.get(rule_id)
        if not rule:
            return None

        rule.enabled = not bool(rule.enabled)
        self._finish_write()
        return rule.enabled
