from linkarchivetools.builders import (
    BaseUrlBuilder,
    EntryBuilder,
    EntryLinkBuilder,
    SourceBuilder,
)
from linkarchivetools.model.definitions import (
    BackgroundJob,
    EntryCompactedTags,
    LinkDataModel,
    ReadLater,
    SourceOperationalData,
    SourcesTable,
)
from linkarchivetools.services import (
    BlockEntryService,
    ConfigurationEntryService,
    EntryRulesService,
    SourceService,
)

from .dbtestcase import DbTestCase


class BuildersTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_base_builder_requires_session(self):
        with self.assertRaises(ValueError):
            BaseUrlBuilder(session=None)

    def test_entry_builder_alias(self):
        self.assertIs(EntryLinkBuilder, EntryBuilder)

    def test_entry_builder_sanitize_policy_rules_and_blocks(self):
        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update(
                {
                    "prefer_https_links": True,
                    "prefer_non_www_links": True,
                    "accept_onion_links": False,
                    "accept_dead_links": False,
                }
            )
            EntryRulesService(session=session).add_entry_rule(
                r".*spam\.example\.com.*",
                block=True,
                name="Block spam",
            )
            BlockEntryService(session=session).add("blocked-domain.org")
            session.commit()

            builder = EntryBuilder(session=session)
            self.assertEqual(
                builder.sanitize_url("www.example.com/article/"),
                "https://example.com/article",
            )

            allowed, reason = builder.can_build("http://abcdef123456.onion")
            self.assertFalse(allowed)
            self.assertIn("Onion", reason)

            allowed, reason = builder.can_build(
                "https://example.com/404", status_code=404
            )
            self.assertFalse(allowed)
            self.assertIn("404", reason)

            allowed, reason = builder.can_build("https://spam.example.com/post")
            self.assertFalse(allowed)
            self.assertIn("Block spam", reason)

            allowed, reason = builder.can_build("https://blocked-domain.org/item")
            self.assertFalse(allowed)
            self.assertIn("blocked-domain.org", reason)

    def test_entry_builder_build_and_save_with_source_rules_and_job(self):
        with self.open_session("input.db") as session:
            source = SourcesTable(
                url="https://feed.example.com/rss",
                title="Feed",
                source_type=SourceService.SOURCE_TYPE_RSS,
                enabled=True,
                language="en",
                age=12,
                auto_tag="news, Tech",
                favicon="https://feed.example.com/favicon.ico",
                auto_add_to_read_later=True,
            )
            session.add(source)
            session.flush()

            EntryRulesService(session=session).add_entry_rule(
                r"https://feed\.example\.com/.*",
                block=False,
                trust=True,
                name="Trust and tag",
                properties={
                    "auto_tag": "featured, #Tech",
                    "apply_age_limit": 16,
                },
            )
            session.commit()

            builder = EntryBuilder(session=session)
            entry = builder.build_and_save(
                link="https://feed.example.com/post-1/",
                title="Post 1",
                source=source,
                tags=["custom"],
                status_code=403,
                ignore_policy=True,
                enqueue_update_job=True,
            )

            self.assertIsNotNone(entry)
            self.assertEqual(entry.link, "https://feed.example.com/post-1")
            self.assertEqual(entry.source_id, source.id)
            self.assertEqual(entry.language, "en")
            self.assertEqual(entry.age, 16)
            self.assertEqual(entry.manual_status_code, 200)
            self.assertEqual(entry.thumbnail, "https://feed.example.com/favicon.ico")

            tags = (
                session.query(EntryCompactedTags.tag)
                .filter_by(entry_id=entry.id)
                .order_by(EntryCompactedTags.tag)
                .all()
            )
            self.assertEqual(
                [t[0] for t in tags], ["custom", "featured", "news", "tech"]
            )

            read_later = session.query(ReadLater).filter_by(entry_id=entry.id).first()
            self.assertIsNotNone(read_later)

            job = (
                session.query(BackgroundJob)
                .filter_by(job="link-update-data", subject=str(entry.id))
                .first()
            )
            self.assertIsNotNone(job)

            # Duplicate rejected
            dup = builder.build_and_save(link="https://feed.example.com/post-1")
            self.assertIsNone(dup)
            self.assertIn("Duplicate", builder.last_rejection_reason)

    def test_source_builder_build_and_save_and_email_scheme(self):
        with self.open_session("input.db") as session:
            EntryRulesService(session=session).add_entry_rule(
                r".*blog\.example\.com.*",
                block=False,
                name="Tag RSS",
                properties={
                    "auto_tag": "blogs",
                    "apply_age_limit": 18,
                },
            )
            session.commit()

            builder = SourceBuilder(session=session)
            source = builder.build_and_save(
                url="https://blog.example.com/feed.xml/",
                title="Blog Feed",
                auto_tag="rss, blogs",
                enqueue_fetch_job=True,
            )

            self.assertIsNotNone(source)
            self.assertEqual(source.url, "https://blog.example.com/feed.xml")
            self.assertEqual(source.auto_tag, "rss, blogs")
            self.assertEqual(source.age, 18)

            op_data = (
                session.query(SourceOperationalData)
                .filter_by(source_id=source.id)
                .first()
            )
            self.assertIsNotNone(op_data)
            self.assertEqual(op_data.number_of_entries, 0)

            job = (
                session.query(BackgroundJob)
                .filter_by(job="process-source", subject=str(source.id))
                .first()
            )
            self.assertIsNotNone(job)

            # Duplicate rejected
            dup = builder.build_and_save(url="https://blog.example.com/feed.xml")
            self.assertIsNone(dup)
            self.assertIn("Duplicate", builder.last_rejection_reason)

            # Non-web EMAIL source permitted
            allowed, reason = builder.can_build(
                "imap://mail.example.com/INBOX",
                source_type=SourceService.SOURCE_TYPE_EMAIL,
            )
            self.assertTrue(allowed, reason)
