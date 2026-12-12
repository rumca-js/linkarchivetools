from sqlalchemy import select

from .definitions import BlockEntry
from .ormservice import OrmService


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
