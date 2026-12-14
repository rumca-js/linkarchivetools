from sqlalchemy import delete as sa_delete, select
from webtoolkit import BaseUrl

from .definitions import LinkDataModel, SourcesTable
from .ormservice import OrmService
from .sourcedata import SourceDataService


class Sources(OrmService):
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
        if not source.enabled:
            return

        if url_obj is None:
            url_obj = BaseUrl(url=source.url)

        url_obj.get_response()

        source_properties = url_obj.get_properties()
        if source_properties:
            properties = {}
            properties["title"] = source_properties["title"]
            properties["favicon"] = source_properties["thumbnail"]
            properties["language"] = source_properties["language"]
            self.update_properties(source=source, properties=properties)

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
        from .entries import Entries

        if source is None and id is not None:
            source = self.get(id=id)

        if source is None:
            return

        url_obj = BaseUrl(url=source.url)
        self.update(source=source, url_obj=url_obj)

        if self.connection is not None:
            entry_controller = Entries(connection=self.connection)
            for entry in url_obj.get_entries():
                entry_controller.add(entry_json=entry)

        sd_controller = SourceDataService(session=self.session)
        sd_controller.mark_read(source=source, url_obj=url_obj)
        if self._owns_session:
            self.session.commit()

    def update_properties(self, source, properties):
        try:
            db_source = self.get(source.id)
            if not db_source:
                return None
            for key, value in properties.items():
                setattr(db_source, key, value)
            self._finish_write()
            return db_source.id
        except Exception as E:
            print(E)
            print(properties)
            raise

    def delete_entries(self, source):
        """
        TODO Remove all entries with source_url = source
        """
        if source:
            self.session.execute(
                sa_delete(LinkDataModel).where(LinkDataModel.source_url == source.url)
            )
            self._finish_write()

    def delete(self, id):
        source = self.get(id)
        if source:
            self.delete_entries(source)

            sources_data = SourceDataService(session=self.session)
            sources_data.delete(source)

            self.session.delete(source)
            self._finish_write()

    def get_with_url(self, source_url):
        return self.session.scalar(
            select(SourcesTable).where(SourcesTable.url == source_url).limit(1)
        )

    def exists(self, source_url):
        return (
            self.session.scalar(
                select(SourcesTable.id)
                .where(SourcesTable.url == source_url)
                .limit(1)
            )
            is not None
        )
