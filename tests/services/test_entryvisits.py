from linkarchivetools.services import (
    ConfigurationEntryService,
    EntryTransitionHistoryService,
    EntryVisitHistoryService,
)

from ..dbtestcase import DbTestCase


class EntryTransitionHistoryServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update(
                {"track_user_navigation": True}
            )

            visits = EntryVisitHistoryService(session=session)
            visits.truncate()
            self.assertEqual(visits.count(), 0)

            transitions = EntryTransitionHistoryService(session=session)
            self.assertEqual(transitions.count(), 0)

    def test_visited(self):
        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update(
                {"track_user_navigation": True}
            )

            visits = EntryVisitHistoryService(session=session)
            visits.truncate()
            self.assertEqual(visits.count(), 0)

            transitions = EntryTransitionHistoryService(session=session)
            self.assertEqual(transitions.count(), 0)

            entry = self.add_entry(session)
            visits.visited(entry)

            self.assertEqual(visits.count(), 1)
            self.assertEqual(transitions.count(), 0)

    def test_visited_two(self):
        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update(
                {"track_user_navigation": True}
            )

            visits = EntryVisitHistoryService(session=session)
            visits.truncate()
            self.assertEqual(visits.count(), 0)

            transitions = EntryTransitionHistoryService(session=session)
            self.assertEqual(transitions.count(), 0)

            entry_google = self.add_entry(session, "https://google.com")
            entry_youtube = self.add_entry(session, "https://youtube.com")

            visits.visited(entry_google)
            visits.visited(entry_youtube)

            self.assertEqual(visits.count(), 2)
            self.assertEqual(transitions.count(), 1)

    def test_session_usage_and_repeat_visit(self):
        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update(
                {"track_user_navigation": True}
            )
            entry_google = self.add_entry(session, "https://google.com")
            entry_youtube = self.add_entry(session, "https://youtube.com")

            visits = EntryVisitHistoryService(session=session)
            transitions = EntryTransitionHistoryService(session=session)

            visits.visited(entry_google)
            visits.visited(entry_google)
            visits.visited(entry_youtube)
            session.commit()

            self.assertEqual(visits.count(), 2)
            self.assertEqual(visits.get_entry_visit(entry_google).visits, 2)
            self.assertEqual(transitions.count(), 1)
            self.assertEqual(
                transitions.get_transition(entry_google, entry_youtube).counter, 1
            )
