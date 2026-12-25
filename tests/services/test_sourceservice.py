from unittest.mock import MagicMock, patch

from sqlalchemy import select

from linkarchivetools.model.definitions import (
    AppLogging,
    BackgroundJob,
    BlockEntry,
    LinkDataModel,
    SourceOperationalData,
    SourcesTable,
)
from linkarchivetools.services import (
    BackgroundJobService,
    ConfigurationEntryService,
    SourceDataService,
    SourceService,
)

from ..dbtestcase import DbTestCase


class SourceServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_requires_session(self):
        with self.assertRaises(ValueError):
            SourceService.get_refresh_status(session=None)
        with self.assertRaises(ValueError):
            SourceService.start_batch_refresh(session=None)
        with self.assertRaises(ValueError):
            SourceService.fetch_source(1, session=None)

    def test_normalize_and_fix_source_type(self):
        self.assertEqual(SourceService.normalize_source_type(None), SourceService.SOURCE_TYPE_RSS)
        self.assertEqual(SourceService.normalize_source_type("  "), SourceService.SOURCE_TYPE_RSS)
        self.assertEqual(SourceService.normalize_source_type("email"), SourceService.SOURCE_TYPE_EMAIL)
        self.assertEqual(SourceService.normalize_source_type("PARSE"), SourceService.SOURCE_TYPE_PARSE)
        self.assertEqual(SourceService.normalize_source_type("unknown"), SourceService.SOURCE_TYPE_RSS)

        with self.open_session("input.db") as session:
            src = SourcesTable(url="https://example.com/feed", title="Feed", source_type="bad")
            session.add(src)
            session.flush()
            fixed = SourceService.fix_source_type(src, session=session)
            self.assertEqual(fixed, SourceService.SOURCE_TYPE_RSS)
            self.assertEqual(src.source_type, SourceService.SOURCE_TYPE_RSS)

    def test_orm_crud_and_delete_unlinks_entries(self):
        with self.open_session("input.db") as session:
            svc = SourceService(session=session)
            svc.truncate()
            self.assertEqual(svc.count(), 0)

            sid = svc.set(
                source_url="https://example.com/feed",
                source_properties={"title": "Example Feed", "language": "en"},
                source_type=SourceService.SOURCE_TYPE_RSS,
            )
            self.assertIsNotNone(sid)
            self.assertTrue(svc.exists("https://example.com/feed"))
            self.assertIsNone(svc.add("https://example.com/feed"))

            src = svc.get(sid)
            self.assertEqual(src.title, "Example Feed")
            svc.disable(src)
            self.assertFalse(svc.get(sid).enabled)
            svc.enable(src)
            self.assertTrue(svc.get(sid).enabled)

            svc.error(src)
            self.assertEqual(SourceDataService(session=session).count(), 1)

            entry = LinkDataModel(
                link="https://example.com/item",
                source_id=sid,
                source_url="https://example.com/feed",
            )
            session.add(entry)
            session.commit()

            self.assertFalse(svc.delete(999999))
            self.assertTrue(svc.delete(sid))
            session.commit()

            self.assertEqual(svc.count(), 0)
            self.assertEqual(SourceDataService(session=session).count(), 0)
            refreshed_entry = session.get(LinkDataModel, entry.id)
            self.assertIsNotNone(refreshed_entry)
            self.assertIsNone(refreshed_entry.source_id)

    def test_process_and_update_delegate_to_fetch_source(self):
        with self.open_session("input.db") as session:
            svc = SourceService(session=session)
            sid = svc.add("https://example.com/rss", source_type=SourceService.SOURCE_TYPE_RSS)
            src = svc.get(sid)
            session.commit()

            with patch.object(
                SourceService, "fetch_source", return_value={"success": True}
            ) as mock_fetch:
                svc.update(src)
                svc.process(id=sid)
                self.assertEqual(mock_fetch.call_count, 2)

                svc.disable(src)
                svc.update(src)
                self.assertEqual(mock_fetch.call_count, 2)

            self.assertIsNone(svc.process())

    def test_start_batch_refresh_and_get_refresh_status(self):
        with self.open_session("input.db") as session:
            BackgroundJobService(session=session).truncate()
            ConfigurationEntryService(session=session).truncate()
            src = SourcesTable(
                url="https://example.com/rss",
                title="Example RSS",
                source_type=SourceService.SOURCE_TYPE_RSS,
                enabled=True,
            )
            session.add(src)
            session.commit()

            idle_status = SourceService.get_refresh_status(session=session)
            self.assertFalse(idle_status["is_running"])

            queued = SourceService.start_batch_refresh(
                source_ids=[src.id], session=session
            )
            self.assertEqual(queued, 1)

            running_status = SourceService.get_refresh_status(session=session)
            self.assertTrue(running_status["is_running"])
            self.assertEqual(running_status["total_sources"], 1)
            self.assertEqual(running_status["current_source_title"], "Example RSS")

    def test_fetch_source_not_found_and_blocked(self):
        with self.open_session("input.db") as session:
            missing = SourceService.fetch_source(999999, session=session)
            self.assertFalse(missing["success"])
            self.assertEqual(missing["status"], "error")

            session.add(BlockEntry(url="blocked-feed.test"))
            src = SourcesTable(
                url="https://blocked-feed.test/rss",
                title="Blocked Feed",
                source_type=SourceService.SOURCE_TYPE_RSS,
            )
            session.add(src)
            session.commit()

            res = SourceService.fetch_source(src.id, session=session)
            self.assertTrue(res["success"])
            self.assertEqual(res["status"], "removed")
            self.assertIsNone(session.get(SourcesTable, src.id))
            logs = list(session.execute(select(AppLogging)).scalars().all())
            self.assertTrue(any("removed" in (l.info_text or "") for l in logs))

    def test_fetch_rss_success_unchanged_and_error(self):
        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update(
                {"accept_non_domain_links": True, "remove_unlisted_entries": False}
            )
            src = SourcesTable(
                url="https://example.com/rss",
                title="https://example.com/rss",
                source_type=SourceService.SOURCE_TYPE_RSS,
            )
            session.add(src)
            session.commit()

            mock_resp = MagicMock()
            mock_resp.is_valid.return_value = True
            mock_resp.get_binary.return_value = b"<rss>v1</rss>"

            mock_client = MagicMock()
            mock_client.get_response.return_value = mock_resp
            mock_client.get_text.return_value = "<rss>v1</rss>"
            mock_client.get_title.return_value = "Updated Feed Title"
            mock_client.get_entries.return_value = [
                {"link": "https://example.com/post-1", "title": "Post 1"}
            ]

            with patch(
                "linkarchivetools.services.sourceservice.UrlWrapper",
                return_value=mock_client,
            ):
                res1 = SourceService.fetch_source(src.id, session=session)
                self.assertTrue(res1["success"])
                self.assertEqual(res1["status"], "completed")
                self.assertEqual(res1["entries_added"], 1)
                self.assertEqual(src.title, "Updated Feed Title")

                res2 = SourceService.fetch_source(src.id, session=session)
                self.assertTrue(res2["success"])
                self.assertEqual(res2["status"], "unchanged")

            failing_client = MagicMock()
            failing_client.get_response.return_value = None
            with patch(
                "linkarchivetools.services.sourceservice.UrlWrapper",
                return_value=failing_client,
            ):
                res3 = SourceService.fetch_source(src.id, session=session)
                self.assertFalse(res3["success"])
                self.assertEqual(res3["status"], "error")
                op_data = session.execute(
                    select(SourceOperationalData).where(
                        SourceOperationalData.source_id == src.id
                    )
                ).scalar_one()
                self.assertEqual(op_data.consecutive_errors, 1)

    def test_fetch_parse_enqueues_link_update_jobs(self):
        with self.open_session("input.db") as session:
            BackgroundJobService(session=session).truncate()
            ConfigurationEntryService(session=session).update(
                {"accept_non_domain_links": True}
            )
            src = SourcesTable(
                url="https://example.com/index",
                title="Index",
                source_type=SourceService.SOURCE_TYPE_PARSE,
            )
            session.add(src)
            session.commit()

            mock_resp = MagicMock()
            mock_resp.is_valid.return_value = True

            mock_client = MagicMock()
            mock_client.get_response.return_value = mock_resp
            mock_client.get_hash.return_value = b"h1"
            mock_client.get_body_hash.return_value = b"b1"
            mock_client.get_title.return_value = "Index Page"
            mock_client.get_content_links.return_value = [
                "https://example.com/article-1"
            ]

            with patch(
                "linkarchivetools.services.sourceservice.UrlWrapper",
                return_value=mock_client,
            ):
                res = SourceService.fetch_source(src.id, session=session)
                self.assertTrue(res["success"])
                self.assertEqual(res["entries_added"], 1)

            jobs = list(session.execute(select(BackgroundJob)).scalars().all())
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0].subject, "https://example.com/article-1")
