from linkarchivetools.services import EntryRulesService
from linkarchivetools.model.definitions import SourcesTable

from ..dbtestcase import DbTestCase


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

    def test_list_rules_filtering_sorting_pagination(self):
        with self.open_session("input.db") as session:
            rules = EntryRulesService(session=session)
            id_b = rules.add_entry_rule(
                "https://b.com", name="Beta", properties={"priority": 20}
            )
            id_a = rules.add_entry_rule(
                "https://a.com", name="Alpha", properties={"priority": 10}
            )
            id_c = rules.add_entry_rule(
                "https://c.com", name="Gamma", properties={"priority": 5}
            )
            rules.update_rule(id_c, enabled=False)

            by_priority = rules.list_rules(enabled_only=True, order_by="priority")
            self.assertEqual([r.id for r in by_priority], [id_a, id_b])

            by_name = rules.list_rules(order_by="name")
            self.assertEqual([r.rule_name for r in by_name], ["Alpha", "Beta", "Gamma"])

            by_id_paged = rules.list_rules(order_by="id", offset=1, limit=1)
            self.assertEqual([r.id for r in by_id_paged], [id_a])

    def test_update_toggle_delete_rule(self):
        with self.open_session("input.db") as session:
            rules = EntryRulesService(session=session)
            rule_id = rules.add_entry_rule("https://example.com", name="Example")

            updated = rules.update_rule(rule_id, rule_name="Renamed", priority=3)
            self.assertIsNotNone(updated)
            self.assertEqual(updated.rule_name, "Renamed")
            self.assertEqual(updated.priority, 3)
            self.assertIsNone(rules.update_rule(999999, rule_name="Missing"))

            self.assertFalse(rules.toggle_rule(rule_id))
            self.assertTrue(rules.toggle_rule(rule_id))
            self.assertIsNone(rules.toggle_rule(999999))

            self.assertTrue(rules.delete_rule(rule_id))
            self.assertFalse(rules.delete_rule(rule_id))
            self.assertEqual(rules.count(), 0)

    def test_match_url_patterns_case_insensitive_and_invalid_regex(self):
        self.assertEqual(
            EntryRulesService.match_url_patterns(
                r".*Example\.com.*, .*other\.org.*",
                "https://EXAMPLE.COM/path",
            ),
            r".*Example\.com.*",
        )
        # Invalid regex is logged and skipped without raising
        self.assertEqual(
            EntryRulesService.match_url_patterns(
                r"[unclosed, .*valid\.com.*",
                "https://valid.com/page",
            ),
            r".*valid\.com.*",
        )
        self.assertIsNone(EntryRulesService.match_url_patterns(r"[unclosed", "https://valid.com"))

    def test_get_matching_rules_scoping_trigger_text_and_effects(self):
        with self.open_session("input.db") as session:
            src1 = SourcesTable(url="https://feed1.example", title="Feed 1")
            src2 = SourcesTable(url="https://feed2.example", title="Feed 2")
            session.add_all([src1, src2])
            session.flush()

            rules = EntryRulesService(session=session)
            id_global = rules.add_entry_rule(
                r".*example\.com.*",
                block=False,
                trust=True,
                name="Global",
                properties={"priority": 20, "auto_tag": "#news, tech #news", "apply_age_limit": 12},
            )
            id_scoped = rules.add_entry_rule(
                "",
                block=False,
                trust=False,
                name="ScopedText",
                source_id=src1.id,
                properties={"priority": 10, "trigger_text": "breaking, alert", "auto_tag": "urgent", "apply_age_limit": 18},
            )

            # Without source: source-scoped rule must NOT match
            matched_no_src = rules.get_matching_rules(
                "https://example.com/post",
                title="Breaking news",
            )
            self.assertEqual([r.id for r in matched_no_src], [id_global])

            # With wrong source: source-scoped rule must NOT match
            matched_src2 = rules.get_matching_rules(
                "https://example.com/post",
                source=src2,
                title="Breaking news",
            )
            self.assertEqual([r.id for r in matched_src2], [id_global])

            # With matching source: both match, ordered by priority (10 then 20)
            matched_src1 = rules.get_matching_rules(
                "https://example.com/post",
                source=src1,
                title="Breaking news",
            )
            self.assertEqual([r.id for r in matched_src1], [id_scoped, id_global])

            trusted, tags, age_limit = EntryRulesService.collect_rule_effects(matched_src1)
            self.assertTrue(trusted)
            self.assertEqual(tags, ["urgent", "news", "tech"])
            self.assertEqual(age_limit, 18)

            # get_rules_for deduplicates when both entry and url match
            deduped = rules.get_rules_for(
                url="https://example.com/post",
                entry={"link": "https://example.com/post"},
            )
            self.assertEqual([r.id for r in deduped], [id_global])
