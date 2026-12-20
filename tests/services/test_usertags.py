from linkarchivetools.services import EntryTagsService

from ..dbtestcase import DbTestCase


class EntryTagsTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            tags = EntryTagsService(session=session)
            tags.truncate()
            self.assertEqual(tags.count(), 0)

    def test_set(self):
        with self.open_session("input.db") as session:
            tags = EntryTagsService(session=session)
            tags.truncate()
            self.assertEqual(tags.count(), 0)

            entry = self.add_entry(session)
            tags.set(entry_id=entry.id, tags="action, comedy")
            self.assertEqual(tags.count(), 1)

    def test_get(self):
        with self.open_session("input.db") as session:
            tags = EntryTagsService(session=session)
            tags.truncate()
            self.assertEqual(tags.count(), 0)

            entry = self.add_entry(session)
            tags.set(entry_id=entry.id, tags="action, comedy")
            self.assertEqual(tags.count(), 1)

            self.assertEqual(tags.get(entry_id=entry.id), "action, comedy")

    def test_get_map(self):
        with self.open_session("input.db") as session:
            tags = EntryTagsService(session=session)
            tags.truncate()
            self.assertEqual(tags.count(), 0)

            entry = self.add_entry(session)
            tags.set(entry_id=entry.id, tags="action, comedy")
            self.assertEqual(tags.count(), 1)

            tags_map = tags.get_map(entry_id=entry.id)
            self.assertEqual(tags_map, ["action", "comedy"])

    def test_cleanup_and_session(self):
        with self.open_session("input.db") as session:
            entry = self.add_entry(session)
            tags = EntryTagsService(session=session)
            tags.set(entry_id=entry.id, tags="action, comedy")
            tags.set(entry_id=99999, tags="orphan")
            session.commit()

            self.assertEqual(tags.count(), 2)
            tags.cleanup()
            session.commit()

            self.assertEqual(tags.count(), 1)
            self.assertEqual(tags.get(entry_id=entry.id), "action, comedy")
