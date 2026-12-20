from linkarchivetools.services import EntryVotes

from ..dbtestcase import DbTestCase


class EntryVotesTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_get_and_set(self):
        with self.open_session("input.db") as session:
            entry = self.add_entry(session)
            votes = EntryVotes(session=session)

            self.assertEqual(votes.get(entry.id), 0)
            self.assertIsNotNone(votes.set(entry.id, 42))
            self.assertEqual(votes.get(entry.id), 42)
            self.assertIsNone(votes.get(99999))
            self.assertIsNone(votes.set(99999, 10))

    def test_session_usage(self):
        with self.open_session("input.db") as session:
            entry = self.add_entry(session)
            votes = EntryVotes(session=session)
            votes.set(entry.id, 77)
            session.commit()
            self.assertEqual(votes.get(entry.id), 77)
