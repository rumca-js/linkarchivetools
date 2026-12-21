from linkarchivetools.model.definitions import (
    EntryCompactedTags,
    LinkDataModel,
    ReadLater,
    SearchHistory,
    SocialData,
    SourceOperationalData,
    SourcesTable,
)
from linkarchivetools.services import DatabaseService, format_file_size

from ..dbtestcase import DbTestCase


class DatabaseServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_requires_session_and_format_size(self):
        with self.assertRaises(ValueError):
            DatabaseService(session=None)
        self.assertEqual(format_file_size(500), "500 B")
        self.assertEqual(format_file_size(2048), "2.0 KB")

    def test_get_database_info_update_name_and_clears(self):
        with self.open_session("input.db") as session:
            src = SourcesTable(url="https://example.com/rss", title="Feed")
            session.add(src)
            session.flush()
            session.add(SourceOperationalData(source_id=src.id))

            entry = LinkDataModel(
                link="https://example.com/1",
                title="One",
                source_id=src.id,
            )
            session.add(entry)
            session.flush()
            session.add(EntryCompactedTags(entry_id=entry.id, tag="news"))
            session.add(ReadLater(entry_id=entry.id, user_id=1))
            session.add(SocialData(entry_id=entry.id, thumbs_up=5))
            session.add(SearchHistory(search_query="python"))
            session.commit()

            svc = DatabaseService(session=session)
            self.assertEqual(svc.update_database_name("My Archive"), "My Archive")
            with self.assertRaises(ValueError):
                svc.update_database_name("   ")

            info = svc.get_database_info()
            self.assertEqual(info["database_name"], "My Archive")
            self.assertEqual(info["tables"]["linkdatamodel"], 1)
            self.assertEqual(info["tables"]["sourcedatamodel"], 1)

            self.assertEqual(svc.clear_search_history(), 1)
            self.assertEqual(svc.clear_social_data(), 1)
            self.assertEqual(svc.clear_read_later(), 1)

            src_counts = svc.clear_sources()
            self.assertEqual(src_counts["sourcedatamodel"], 1)

            link_counts = svc.clear_links()
            self.assertEqual(link_counts["linkdatamodel"], 1)
            self.assertEqual(link_counts["entrycompactedtags"], 1)

            session.add(SearchHistory(search_query="again"))
            session.flush()
            self.assertEqual(svc.truncate_table("searchhistory"), 1)

            with self.assertRaises(ValueError):
                svc.truncate_table("unknown_table")
