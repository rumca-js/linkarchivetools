from linkarchivetools.services import CheckLaterService

from ..dbtestcase import DbTestCase


class CheckLaterTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()
            self.assertEqual(laters.count(), 0)

    def test_check_later(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()
            self.assertEqual(laters.count(), 0)

            entry = self.add_entry(session)
            laters.check_later(entry)

    def test_not_check_later(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()
            self.assertEqual(laters.count(), 0)

            entry = self.add_entry(session)
            laters.check_later(entry)
            laters.not_check_later(entry)
            self.assertEqual(laters.count(), 0)

    def test_is_checked__false(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()
            self.assertEqual(laters.count(), 0)

            entry = self.add_entry(session)
            self.assertFalse(laters.is_checked(entry))

    def test_is_checked__true(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()
            self.assertEqual(laters.count(), 0)

            entry = self.add_entry(session)
            laters.check_later(entry)
            self.assertTrue(laters.is_checked(entry))

    def test_get(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()
            self.assertEqual(laters.count(), 0)

            entry = self.add_entry(session)
            laters.check_later(entry)

            row = laters.get(entry_id=entry.id)
            self.assertTrue(row)

    def test_get_entries(self):
        with self.open_session("input.db") as session:
            laters = CheckLaterService(session=session)
            laters.truncate()

            entry = self.add_entry(session)
            laters.check_later(entry)

            entries = laters.get_entries()
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0].id, entry.id)
            self.assertEqual(laters.get_all_entry_ids(), [entry.id])

    def test_session_usage(self):
        with self.open_session("input.db") as session:
            entry = self.add_entry(session)
            laters = CheckLaterService(session=session)
            self.assertTrue(laters.check_later(entry))
            session.commit()

            self.assertTrue(laters.is_checked(entry))
            self.assertEqual(laters.get_all_entry_ids(), [entry.id])
            self.assertEqual(len(laters.get_entries()), 1)
            self.assertTrue(laters.not_check_later(entry))
            session.commit()
            self.assertFalse(laters.is_checked(entry))
