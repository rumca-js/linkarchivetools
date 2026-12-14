from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.model import (
    DbConnection,
    Entries,
    EntryVotes,
)

from .dbtestcase import DbTestCase


class EntryVotesTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()
        self.connection = DbConnection("input.db")

    def add_entry(self):
        entries = Entries(connection=DbConnection("input.db"))
        new_id = entries.add(entry_json={"link": "https://google.com"})
        self.assertIsNotNone(new_id)
        return entries.get(id=new_id)

    def test_get_and_set_connection(self):
        entry = self.add_entry()
        votes = EntryVotes(connection=self.connection)

        self.assertEqual(votes.get(entry.id), 0)
        self.assertIsNotNone(votes.set(entry.id, 42))
        self.assertEqual(votes.get(entry.id), 42)
        self.assertIsNone(votes.get(99999))
        self.assertIsNone(votes.set(99999, 10))

    def test_session_usage(self):
        entry = self.add_entry()
        engine = create_engine("sqlite:///input.db")
        with Session(engine) as session:
            votes = EntryVotes(session=session)
            votes.set(entry.id, 77)
            session.commit()
            self.assertEqual(votes.get(entry.id), 77)
