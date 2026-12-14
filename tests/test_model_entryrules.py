from linkarchivetools.model import EntryRulesService

from .dbtestcase import DbTestCase


class EntryRulesTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_constructor(self):
        with self.open_session("input.db") as session:
            rules = EntryRulesService(session=session)
            self.assertEqual(rules.count(), 0)

    def test_add(self):
        with self.open_session("input.db") as session:
            rules = EntryRulesService(session=session)
            rules.add_entry_rule("https://google.com")
            self.assertEqual(rules.count(), 1)

    def test_is_blocked(self):
        with self.open_session("input.db") as session:
            rules = EntryRulesService(session=session)
            rules.add_entry_rule("https://google.com", block=True)
            self.assertEqual(rules.count(), 1)

            self.assertFalse(rules.is_url_blocked("https://youtube.com"))
            self.assertTrue(rules.is_url_blocked("https://google.com"))

    def test_get_rules_for(self):
        with self.open_session("input.db") as session:
            rules_controller = EntryRulesService(session=session)
            rules_controller.add_entry_rule("https://google.com", block=True)
            self.assertEqual(rules_controller.count(), 1)

            rules = rules_controller.get_rules_for(url="https://youtube.com")
            self.assertEqual(len(rules), 0)

            rules = rules_controller.get_rules_for(url="https://google.com")
            self.assertEqual(len(rules), 1)

    def test_set_entry_rules_and_session(self):
        with self.open_session("input.db") as session:
            rules = EntryRulesService(session=session)
            rules.set_entry_rules("https://example.com\nhttps://other.com")
            session.commit()

            self.assertEqual(rules.count(), 2)
            self.assertTrue(rules.is_url_blocked("https://example.com/page"))
            self.assertFalse(rules.is_url_blocked("https://unrelated.com"))
