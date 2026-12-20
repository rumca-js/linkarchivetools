from sqlalchemy import select

from ..model.definitions import EntryCompactedTags, LinkDataModel
from .ormservice import OrmService


class EntryTagsService(OrmService):
    model_class = EntryCompactedTags

    def get(self, entry_id):
        """
        Return tag string
        """
        row = self.session.scalar(
            select(EntryCompactedTags)
            .where(EntryCompactedTags.entry_id == entry_id)
            .limit(1)
        )
        if row:
            tags = row.tag
            if tags and tags.endswith(","):
                tags = tags[:-1]
            return tags

        return ""

    def get_map(self, entry_id):
        tags = self.get(entry_id=entry_id)
        if tags:
            return [tag.strip() for tag in tags.split(",")]

    def set(self, entry_id, tags):
        """
        Tags is string
        """
        if tags and not tags.endswith(","):
            tags = tags + ","

        compacted_tags = list(
            self.session.scalars(
                select(EntryCompactedTags).where(
                    EntryCompactedTags.entry_id == entry_id
                )
            )
        )

        updated = False
        for compacted_tag in compacted_tags:
            if updated:
                self.session.delete(compacted_tag)
            else:
                compacted_tag.tag = tags
                compacted_tag.entry_id = entry_id
                updated = True

        if not updated:
            self.session.add(EntryCompactedTags(tag=tags, entry_id=entry_id))

        self._finish_write()

    def cleanup(self):
        compacted_tags = list(self.session.scalars(select(EntryCompactedTags)))
        for compacted_tag in compacted_tags:
            if (
                compacted_tag.entry_id is None
                or self.session.get(LinkDataModel, compacted_tag.entry_id) is None
            ):
                self.session.delete(compacted_tag)
        self._finish_write()
