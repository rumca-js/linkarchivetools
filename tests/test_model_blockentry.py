from linkarchivetools.model import BlockEntryService

from .dbtestcase import DbTestCase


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
