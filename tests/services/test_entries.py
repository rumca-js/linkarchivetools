from datetime import datetime

from linkarchivetools.services import Entries

from ..dbtestcase import DbTestCase


class EntriesTest(DbTestCase):
    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            entries = Entries(session=session)
            self.assertEqual(entries.count(), 0)

    def test_add__link(self):
        self.create_clean_db("test.db")

        with self.open_session("test.db") as session:
            entries = Entries(session=session)
            self.assertEqual(entries.count(), 0)

            new_id = entries.add(entry_json={"link": "https://google.com"})
            self.assertIsNotNone(new_id)
            self.assertEqual(entries.count(), 1)

    def test_add__date_published(self):
        self.create_clean_db("test.db")

        with self.open_session("test.db") as session:
            entries = Entries(session=session)
            self.assertEqual(entries.count(), 0)

            new_id = entries.add(
                entry_json={
                    "link": "https://google.com",
                    "date_published": datetime.now(),
                }
            )
            self.assertIsNotNone(new_id)
            self.assertEqual(entries.count(), 1)

    def test_get(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            entries = Entries(session=session)
            self.assertEqual(entries.count(), 0)

            new_id = entries.add(entry_json={"link": "https://google.com"})
            self.assertIsNotNone(new_id)
            self.assertEqual(entries.count(), 1)
            self.assertTrue(entries.get(id=new_id))

    def test_delete(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            entries = Entries(session=session)
            self.assertEqual(entries.count(), 0)

            new_id = entries.add(entry_json={"link": "https://google.com"})
            self.assertIsNotNone(new_id)
            self.assertEqual(entries.count(), 1)

            entries.delete(id=int(new_id))
            self.assertEqual(entries.count(), 0)

    def test_delete__get_where(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            entries_controller = Entries(session=session)
            self.assertEqual(entries_controller.count(), 0)

            new_id = entries_controller.add(entry_json={"link": "https://google.com"})
            self.assertIsNotNone(new_id)
            self.assertEqual(entries_controller.count(), 1)

            for entry in entries_controller.get_where({}):
                entries_controller.delete(id=int(entry.id))

            self.assertEqual(entries_controller.count(), 0)

    def test_cleanup(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            entries_controller = Entries(session=session)
            self.assertEqual(entries_controller.count(), 0)

            new_id = entries_controller.add(entry_json={"link": "https://google.com"})
            self.assertIsNotNone(new_id)
            self.assertEqual(entries_controller.count(), 1)

            entries_controller.cleanup()
            self.assertEqual(entries_controller.count(), 1)

    def test_session_usage(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            entries = Entries(session=session)
            entry_id = entries.add({"link": "https://example.com"})
            session.commit()

            self.assertIsNotNone(entry_id)
            self.assertEqual(entries.count(), 1)
            self.assertTrue(entries.exists("https://example.com"))

            entries.delete(entry_id)
