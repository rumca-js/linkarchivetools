import logging
from typing import List, Optional

from sqlalchemy import func, or_, select

from .definitions import BlockEntry
from .ormservice import OrmService

logger = logging.getLogger(__name__)


class BlockEntryService(OrmService):
    model_class = BlockEntry

    def is_blocked(self, domain_only_url):
        return self.get_entry(domain_only_url)

    def get_entry(self, domain_only_url):
        return self.session.scalar(
            select(BlockEntry)
            .where(BlockEntry.url == domain_only_url)
            .limit(1)
        )

    def add(self, url):
        existing = self.get_entry(url)
        if existing:
            return None

        entry = BlockEntry(url=url)
        self.session.add(entry)
        self._finish_write()
        return entry.id

    def get_matching_entries(
        self,
        url: str,
        raw_url: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[BlockEntry]:
        """Return BlockEntry rows whose ``url`` is a case-insensitive substring of ``url`` or ``raw_url``."""
        cleaned = (url or "").strip().lower()
        raw = (raw_url or "").strip().lower()
        if not cleaned and not raw:
            return []

        conditions = []
        if cleaned:
            conditions.append(func.instr(cleaned, func.lower(BlockEntry.url)) > 0)
        if raw and raw != cleaned:
            conditions.append(func.instr(raw, func.lower(BlockEntry.url)) > 0)

        stmt = select(BlockEntry).where(
            func.length(func.trim(BlockEntry.url)) > 0,
            or_(*conditions) if len(conditions) > 1 else conditions[0],
        )
        if limit is not None:
            stmt = stmt.limit(limit)

        try:
            return list(self.session.scalars(stmt).all())
        except Exception as err:
            logger.debug(
                "Database instr query failed (%s); falling back to Python matching",
                err,
            )
            fallback_stmt = select(BlockEntry).where(
                func.length(func.trim(BlockEntry.url)) > 0
            )
            matched: List[BlockEntry] = []
            for entry in self.session.scalars(fallback_stmt).all():
                pattern = (entry.url or "").strip().lower()
                if not pattern:
                    continue
                if (cleaned and pattern in cleaned) or (raw and pattern in raw):
                    matched.append(entry)
                    if limit is not None and len(matched) >= limit:
                        break
            return matched

    def get_matching_entry(
        self,
        url: str,
        raw_url: Optional[str] = None,
    ) -> Optional[BlockEntry]:
        """Return the first BlockEntry matching ``url`` or ``raw_url``, or None."""
        matches = self.get_matching_entries(url, raw_url=raw_url, limit=1)
        return matches[0] if matches else None
