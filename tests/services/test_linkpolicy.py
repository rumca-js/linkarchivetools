from linkarchivetools.services import (
    BlockEntryService,
    ConfigurationEntryService,
    EntryRulesService,
    LinkEvaluationResult,
    LinkPolicyService,
)

from ..dbtestcase import DbTestCase


class LinkPolicyTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_sanitize_url_preferences_and_onion(self):
        with self.open_session("input.db") as session:
            cfg = ConfigurationEntryService(session=session).update(
                {"prefer_https_links": True, "prefer_non_www_links": True}
            )
            policy = LinkPolicyService(session=session, config=cfg)

            self.assertEqual(
                policy.sanitize_url("www.example.com/path/"),
                "https://example.com/path",
            )
            self.assertEqual(
                policy.sanitize_url("http://abcdef123456.onion/"),
                "http://abcdef123456.onion",
            )
            self.assertEqual(policy.sanitize_url("   "), "")

    def test_evaluate_url_configuration_policies(self):
        with self.open_session("input.db") as session:
            cfg = ConfigurationEntryService(session=session).update(
                {
                    "accept_onion_links": False,
                    "accept_ip_links": False,
                    "accept_dead_links": False,
                    "accept_unknown_links": False,
                }
            )
            policy = LinkPolicyService(session=session, config=cfg)

            self.assertFalse(policy.evaluate_url("").allowed)
            self.assertFalse(policy.evaluate_url("http://192.168.1.1/test").allowed)
            self.assertFalse(policy.evaluate_url("http://exampleonion.onion").allowed)
            self.assertFalse(
                policy.evaluate_url("https://example.com", status_code=404).allowed
            )
            self.assertTrue(
                policy.evaluate_url(
                    "https://example.com", status_code=404, ignore_policy=True
                ).allowed
            )
            self.assertFalse(policy.evaluate_url("gemini://files.example.com").allowed)
            self.assertTrue(
                policy.evaluate_url(
                    "gemini://files.example.com", allow_non_web_scheme=True
                ).allowed
            )

    def test_evaluate_url_rules_blocks_and_effects(self):
        with self.open_session("input.db") as session:
            cfg = ConfigurationEntryService(session=session).update(
                {"accept_domain_links": True, "accept_non_domain_links": True}
            )
            rules = EntryRulesService(session=session)
            rules.add_entry_rule(
                r".*blocked-by-rule\.com.*",
                block=True,
                name="BlockRule",
            )
            rules.add_entry_rule(
                r".*trusted\.com.*",
                block=False,
                trust=True,
                name="TrustRule",
                properties={"auto_tag": "good, #featured", "apply_age_limit": 16},
            )
            blocks = BlockEntryService(session=session)
            blocks.add("tracker.bad")

            policy = LinkPolicyService(session=session, config=cfg)

            allowed_res = policy.evaluate_url("https://trusted.com/article")
            self.assertIsInstance(allowed_res, LinkEvaluationResult)
            self.assertTrue(allowed_res.allowed)
            self.assertIsNone(allowed_res.rejection_reason)
            self.assertTrue(allowed_res.is_trusted)
            self.assertEqual(allowed_res.auto_tags, ["good", "featured"])
            self.assertEqual(allowed_res.age_limit, 16)

            rule_blocked = policy.can_add_url("https://blocked-by-rule.com/x")
            self.assertEqual(
                rule_blocked, (False, "URL blocked by entry rule 'BlockRule'.")
            )

            entry_blocked = policy.can_add_url("https://sub.tracker.bad/pixel")
            self.assertEqual(
                entry_blocked, (False, "URL blocked by block entry 'tracker.bad'.")
            )

    def test_evaluate_url_ignores_disabled_rule(self):
        with self.open_session("input.db") as session:
            cfg = ConfigurationEntryService(session=session).update(
                {"accept_domain_links": True, "accept_non_domain_links": True}
            )
            rules = EntryRulesService(session=session)
            rules.add_entry_rule(
                r".*disabled-block\.org.*",
                block=True,
                name="DisabledBlockRule",
                properties={"enabled": False},
            )

            res = LinkPolicyService(session=session, config=cfg).evaluate_url(
                "https://disabled-block.org/home"
            )
            self.assertTrue(res.allowed)
            self.assertIsNone(res.rejection_reason)
            self.assertEqual(res.matching_rules, [])

    def test_evaluate_url_both_rule_and_block_entry(self):
        with self.open_session("input.db") as session:
            cfg = ConfigurationEntryService(session=session).update(
                {"accept_domain_links": True, "accept_non_domain_links": True}
            )
            rules = EntryRulesService(session=session)
            rules.add_entry_rule(
                r".*spamdomain\.com.*",
                block=True,
                name="SpamRule",
                properties={"auto_tag": "spam"},
            )
            BlockEntryService(session=session).add("spamdomain.com")

            res = LinkPolicyService(session=session, config=cfg).evaluate_url(
                "https://spamdomain.com/buy"
            )
            self.assertFalse(res.allowed)
            self.assertEqual(res.rejection_reason, "URL blocked by entry rule 'SpamRule'.")
            self.assertEqual(len(res.matching_rules), 1)
            self.assertEqual(len(res.matching_block_entries), 1)
