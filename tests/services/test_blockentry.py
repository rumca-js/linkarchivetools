from linkarchivetools.services import BlockEntryService

from ..dbtestcase import DbTestCase


class BlockEntryTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            block_list = BlockEntryService(session=session)
            block_list.truncate()
            self.assertEqual(block_list.count(), 0)

    def test_add(self):
        with self.open_session("input.db") as session:
            block_list = BlockEntryService(session=session)
            block_list.truncate()

            block_list.add("https://google.com")
            self.assertEqual(block_list.count(), 1)

    def test_is_blocked(self):
        with self.open_session("input.db") as session:
            block_list = BlockEntryService(session=session)
            block_list.truncate()
            block_list.add("https://google.com")
            self.assertEqual(block_list.count(), 1)

            self.assertFalse(block_list.is_blocked("https://youtube.com"))
            self.assertTrue(block_list.is_blocked("https://google.com"))

    def test_get_matching_entries_substring_case_and_raw_url(self):
        with self.open_session("input.db") as session:
            block_list = BlockEntryService(session=session)
            block_list.truncate()
            block_list.add("Tracker.Example")
            block_list.add("ads.net")
            block_list.add("   ")

            self.assertEqual(block_list.get_matching_entries(""), [])

            matches = block_list.get_matching_entries("https://sub.tracker.example/pixel")
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].url, "Tracker.Example")

            raw_matches = block_list.get_matching_entries(
                "https://clean.example/path",
                raw_url="https://ads.net/redirect",
            )
            self.assertEqual([m.url for m in raw_matches], ["ads.net"])

            first = block_list.get_matching_entry("https://tracker.example/ads.net")
            self.assertIsNotNone(first)
            limited = block_list.get_matching_entries("https://tracker.example/ads.net", limit=1)
            self.assertEqual(len(limited), 1)
