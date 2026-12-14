from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.model import (
   DbConnection,
   EntryVisitHistoryService,
   EntryTransitionHistoryService,
   Entries,
   ConfigurationEntryService,
)

from .dbtestcase import DbTestCase


class EntryTransitionHistoryServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()
        self.connection = DbConnection("input.db")

    def add_entry(self, link=None):
        entries = Entries(connection=DbConnection("input.db"))

        entry_json = {}
        if link is None:
            entry_json["link"] = "https://google.com"
        else:
            entry_json["link"] = link

        new_id = entries.add(entry_json=entry_json)
        self.assertTrue(new_id is not None)

        entry = entries.get(id=new_id)
        return entry

    def test_constructor(self):
        ConfigurationEntryService(self.connection).update({"track_user_navigation" : True})

        # call tested function
        visits = EntryVisitHistoryService(connection=self.connection)
        visits.truncate()

        self.assertEqual(visits.count(), 0)

        transitions = EntryTransitionHistoryService(connection=self.connection)
        self.assertEqual(transitions.count(), 0)

    def test_visited(self):
        ConfigurationEntryService(self.connection).update({"track_user_navigation" : True})

        visits = EntryVisitHistoryService(connection=self.connection)
        visits.truncate()

        self.assertEqual(visits.count(), 0)
        transitions = EntryTransitionHistoryService(connection=self.connection)
        self.assertEqual(transitions.count(), 0)

        entry = self.add_entry()

        # call tested function
        visits.visited(entry)

        self.assertEqual(visits.count(), 1)
        self.assertEqual(transitions.count(), 0)

    def test_visited_two(self):
        ConfigurationEntryService(self.connection).update({"track_user_navigation" : True})

        visits = EntryVisitHistoryService(connection=self.connection)
        visits.truncate()

        self.assertEqual(visits.count(), 0)
        transitions = EntryTransitionHistoryService(connection=self.connection)
        self.assertEqual(transitions.count(), 0)

        entry_google = self.add_entry("https://google.com")
        entry_youtube = self.add_entry("https://youtube.com")

        # call tested function
        visits.visited(entry_google)
        visits.visited(entry_youtube)

        self.assertEqual(visits.count(), 2)
        self.assertEqual(transitions.count(), 1)

    def test_session_usage_and_repeat_visit(self):
        ConfigurationEntryService(self.connection).update({"track_user_navigation": True})
        entry_google = self.add_entry("https://google.com")
        entry_youtube = self.add_entry("https://youtube.com")

        engine = create_engine("sqlite:///input.db")
        with Session(engine) as session:
            visits = EntryVisitHistoryService(session=session)
            transitions = EntryTransitionHistoryService(session=session)

            visits.visited(entry_google)
            visits.visited(entry_google)
            visits.visited(entry_youtube)
            session.commit()

            self.assertEqual(visits.count(), 2)
            self.assertEqual(visits.get_entry_visit(entry_google).visits, 2)
            self.assertEqual(transitions.count(), 1)
            self.assertEqual(transitions.get_transition(entry_google, entry_youtube).counter, 1)
