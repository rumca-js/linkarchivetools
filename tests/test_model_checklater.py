from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.model import (
   DbConnection,
   CheckLaterService,
   Entries,
)
from linkarchivetools.utils.reflected import (
   ReflectedEntryTable,
)

from .dbtestcase import DbTestCase


class CheckLaterTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()
        self.connection = DbConnection("input.db")

    def test_constructor(self):
        # call tested function
        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        self.assertEqual(laters.count(), 0)

    def add_entry(self):
        entries = Entries(connection=DbConnection("input.db"))
        self.assertEqual(entries.count(), 0)

        entry_json = {}
        entry_json["link"] = "https://google.com"

        new_id = entries.add(entry_json=entry_json)
        self.assertTrue(new_id is not None)

        entry = entries.get(id=new_id)
        return entry

    def test_check_later(self):
        connection = DbConnection("input.db")

        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        self.assertEqual(laters.count(), 0)

        entry = self.add_entry()

        # call tested function
        laters.check_later(entry)

    def test_not_check_later(self):
        connection = DbConnection("input.db")

        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        self.assertEqual(laters.count(), 0)

        entry = self.add_entry()

        laters.check_later(entry)
        laters.not_check_later(entry)

        self.assertEqual(laters.count(), 0)

    def test_is_checked__false(self):
        connection = DbConnection("input.db")

        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        self.assertEqual(laters.count(), 0)

        entry = self.add_entry()

        # call tested function
        status = laters.is_checked(entry)
        self.assertFalse(status)

    def test_is_checked__true(self):
        connection = DbConnection("input.db")

        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        self.assertEqual(laters.count(), 0)

        entry = self.add_entry()

        laters.check_later(entry)

        # call tested function
        status = laters.is_checked(entry)
        self.assertTrue(status)

    def test_get(self):
        connection = DbConnection("input.db")

        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        self.assertEqual(laters.count(), 0)

        entry = self.add_entry()

        laters.check_later(entry)

        # call tested function
        row = laters.get(entry_id = entry.id)
        self.assertTrue(row)

    def test_get_entries(self):
        laters = CheckLaterService(connection=self.connection)
        laters.truncate()

        entry = self.add_entry()
        laters.check_later(entry)

        entries = laters.get_entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].id, entry.id)
        self.assertEqual(laters.get_all_entry_ids(), [entry.id])

    def test_session_usage(self):
        entry = self.add_entry()

        engine = create_engine("sqlite:///input.db")
        with Session(engine) as session:
            laters = CheckLaterService(session=session)
            self.assertTrue(laters.check_later(entry))
            session.commit()

            self.assertTrue(laters.is_checked(entry))
            self.assertEqual(laters.get_all_entry_ids(), [entry.id])
            self.assertEqual(len(laters.get_entries()), 1)
            self.assertTrue(laters.not_check_later(entry))
            session.commit()
            self.assertFalse(laters.is_checked(entry))
