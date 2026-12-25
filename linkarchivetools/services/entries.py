from datetime import datetime
from typing import Any, Iterable, Optional

from sqlalchemy import delete as sa_delete, select
from webtoolkit import BaseUrl

from ..model.definitions import (
    ConfigurationEntry,
    EntryCompactedTags,
    EntryTransitionHistory,
    EntryVisitHistory,
    LinkDataModel,
    ReadLater,
    SocialData,
    SourcesTable,
)
from .ormservice import OrmService
from .socialdata import SocialDataService


class Entries(OrmService):
    model_class = LinkDataModel

    STATUS_UNDEFINED = 0
    STATUS_DEAD = 500
    STATUS_ACTIVE = 200

    def add(self, entry_json, source=None):
        if self.exists(link=entry_json["link"]):
            return None

        data = dict(entry_json)

        if source:
            data["source_url"] = source.url
            data["source_id"] = source.id

        for key in ("source", "feed_entry", "link_canonical", "tags"):
            data.pop(key, None)

        data["date_created"] = datetime.now()

        allowed_columns = {col.key for col in LinkDataModel.__table__.columns}
        filtered = {k: v for k, v in data.items() if k in allowed_columns}

        try:
            entry = LinkDataModel(**filtered)
            self.session.add(entry)
            self._finish_write()
            return entry.id
        except Exception as E:
            print(E)
            print(data)
            raise

    def update_all(self):
        for entry in self.session.scalars(select(LinkDataModel)):
            self.update(entry)

    def update(self, entry, url_obj=None):
        if url_obj is None:
            url_obj = BaseUrl(url=entry.link)

        url_obj.get_response()

        url_properties = url_obj.get_properties()
        if url_properties:
            properties = {}
            properties["title"] = url_properties["title"]
            properties["description"] = url_properties["description"]
            properties["language"] = url_properties["language"]
            properties["author"] = url_properties["author"]
            properties["album"] = url_properties["album"]
            properties["date_published"] = url_properties["date_published"]
            properties["date_update_last"] = datetime.now()

            response = url_obj.get_response()
            if response:
                properties["status_code"] = response.get_status_code()
                properties["contents_hash"] = url_obj.get_hash()
                properties["body_hash"] = url_obj.get_body_hash()
                properties["meta_hash"] = url_obj.get_meta_hash()
            self.update_properties(entry, properties)

    def update_properties(self, entry, properties):
        try:
            db_entry = self.get(entry.id)
            if not db_entry:
                return False
            for key, value in properties.items():
                setattr(db_entry, key, value)
            self._finish_write()
            return True
        except Exception as E:
            print(E)
            print(properties)
            raise

    def delete(self, id):
        socialdata = SocialDataService(session=self.session)
        socialdata.delete(entry_id=id)

        self.session.execute(
            sa_delete(EntryVisitHistory).where(EntryVisitHistory.entry_id == id)
        )
        self.session.execute(
            sa_delete(EntryTransitionHistory).where(
                EntryTransitionHistory.entry_from_id == id
            )
        )
        self.session.execute(
            sa_delete(EntryTransitionHistory).where(
                EntryTransitionHistory.entry_to_id == id
            )
        )
        self.session.execute(
            sa_delete(EntryCompactedTags).where(EntryCompactedTags.entry_id == id)
        )
        self.session.execute(sa_delete(ReadLater).where(ReadLater.entry_id == id))

        entry = self.get(id)
        if entry:
            self.session.delete(entry)
        self._finish_write()

    def get_where(self, conditions=None):
        stmt = select(LinkDataModel)
        if conditions:
            for key, value in conditions.items():
                stmt = stmt.where(getattr(LinkDataModel, key) == value)
        return list(self.session.scalars(stmt))

    def get_by_link(self, link: str) -> Optional[LinkDataModel]:
        """Return the first LinkDataModel matching ``link``, or None."""
        return self.session.scalar(
            select(LinkDataModel).where(LinkDataModel.link == link).limit(1)
        )

    def delete_entries(self, entry_ids: Iterable[int]) -> int:
        """Batch-delete entries and their dependent rows, returning deleted count."""
        id_list = list(entry_ids)
        if not id_list:
            return 0

        self.session.execute(
            sa_delete(SocialData).where(SocialData.entry_id.in_(id_list))
        )
        self.session.execute(
            sa_delete(EntryVisitHistory).where(EntryVisitHistory.entry_id.in_(id_list))
        )
        self.session.execute(
            sa_delete(EntryTransitionHistory).where(
                EntryTransitionHistory.entry_from_id.in_(id_list)
                | EntryTransitionHistory.entry_to_id.in_(id_list)
            )
        )
        self.session.execute(
            sa_delete(EntryCompactedTags).where(EntryCompactedTags.entry_id.in_(id_list))
        )
        self.session.execute(
            sa_delete(ReadLater).where(ReadLater.entry_id.in_(id_list))
        )
        result = self.session.execute(
            sa_delete(LinkDataModel).where(LinkDataModel.id.in_(id_list))
        )
        self._finish_write()
        return result.rowcount or 0

    @staticmethod
    def apply_retention_filters(
        stmt: Any, config: Optional[ConfigurationEntry]
    ) -> Any:
        """Apply ConfigurationEntry retention protection filters to a LinkDataModel query."""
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

    def exists(self, link):
        return (
            self.session.scalar(
                select(LinkDataModel.id).where(LinkDataModel.link == link).limit(1)
            )
            is not None
        )

    def delete_where(self, conditions):
        for entry in self.get_where(conditions):
            self.delete(entry.id)

    def cleanup(self):
        """
        Cleans up invalid entries.
        Should not be removed, just disconnected from invalid sources
        """
        for entry in self.session.scalars(
            select(LinkDataModel).where(LinkDataModel.source_id.is_not(None))
        ):
            if self.session.get(SourcesTable, entry.source_id) is None:
                entry.source_id = None
        self._finish_write()

    def delete_invalid_sources(self):
        """
        Removes invalid entries
        """
        for entry in self.session.scalars(
            select(LinkDataModel).where(LinkDataModel.source_id.is_not(None))
        ):
            if self.session.get(SourcesTable, entry.source_id) is None:
                self.session.delete(entry)
        self._finish_write()
