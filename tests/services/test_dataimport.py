import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from linkarchivetools.model.definitions import (
    BackgroundJob,
    LinkDataModel,
    ReadLater,
    SourcesTable,
)
from linkarchivetools.services import (
    ConfigurationEntryService,
    ImportService,
    JOB_IMPORT_DATA,
)

from ..dbtestcase import DbTestCase


class DataImportServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_requires_session_and_import_root(self):
        with self.assertRaises(ValueError):
            ImportService(session=None)

        with self.open_session("input.db") as session:
            ConfigurationEntryService(session=session).update({"data_import_path": ""})
            session.commit()

            svc = ImportService(session=session)
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError):
                    svc.get_import_root()

            with tempfile.TemporaryDirectory() as tmpdir:
                with patch.dict(os.environ, {"YAFR_IMPORT_DIR": tmpdir}, clear=True):
                    self.assertEqual(svc.get_import_root(), Path(tmpdir).resolve())

    def test_import_root_from_config_path_sandboxing_and_listing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            import_dir = Path(tmpdir) / "imports"
            import_dir.mkdir()
            (import_dir / "links.json").write_text(
                json.dumps([{"link": "https://example.com/a", "title": "A"}]),
                encoding="utf-8",
            )
            sub = import_dir / "feeds"
            sub.mkdir()
            (sub / "rss.json").write_text(
                json.dumps(
                    [{"url": "https://example.com/rss.xml", "source_type": "RSS"}]
                ),
                encoding="utf-8",
            )

            with self.open_session("input.db") as session:
                ConfigurationEntryService(session=session).update(
                    {"data_import_path": str(import_dir)}
                )
                session.commit()

                svc = ImportService(session=session)
                self.assertEqual(svc.get_import_root(), import_dir.resolve())

                with self.assertRaises(ValueError):
                    svc.resolve_import_path("../outside.json")
                with self.assertRaises(ValueError):
                    svc.resolve_import_path("/etc/passwd")

                entries = svc.list_import_entries()
                self.assertEqual([e["name"] for e in entries], ["feeds", "links.json"])

                val_links = svc.validate_path("links.json")
                self.assertEqual(val_links["detected_type"], "links")
                self.assertEqual(val_links["file_count"], 1)

                val_sources = svc.validate_path("feeds")
                self.assertEqual(val_sources["detected_type"], "sources")
                self.assertEqual(val_sources["file_count"], 1)

    def test_import_links_and_sources_with_caller_commit_and_duplicate_skip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            import_dir = Path(tmpdir)
            (import_dir / "links.json").write_text(
                json.dumps(
                    [
                        {
                            "link": "https://example.com/post-1",
                            "title": "Post 1",
                            "tags": ["news", "tech"],
                            "read_later": True,
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (import_dir / "sources.json").write_text(
                json.dumps(
                    [
                        {
                            "url": "https://example.com/feed.xml",
                            "title": "Feed",
                            "source_type": "RSS",
                        }
                    ]
                ),
                encoding="utf-8",
            )

            with self.open_session("input.db") as session:
                ConfigurationEntryService(session=session).update(
                    {"data_import_path": str(import_dir)}
                )
                session.commit()

                svc = ImportService(session=session)

                res_links = svc.import_path("links.json")
                self.assertEqual(res_links["imported"], 1)
                self.assertEqual(res_links["skipped"], 0)
                self.assertEqual(res_links["failed"], 0)

                res_sources = svc.import_path("sources.json")
                self.assertEqual(res_sources["imported"], 1)
                self.assertEqual(res_sources["skipped"], 0)

                session.commit()

                entry = (
                    session.query(LinkDataModel)
                    .filter_by(link="https://example.com/post-1")
                    .first()
                )
                self.assertIsNotNone(entry)
                self.assertIsNotNone(
                    session.query(ReadLater).filter_by(entry_id=entry.id).first()
                )
                self.assertIsNotNone(
                    session.query(SourcesTable)
                    .filter_by(url="https://example.com/feed.xml")
                    .first()
                )

                # Re-import skips duplicates
                res_dup = svc.import_path("links.json")
                self.assertEqual(res_dup["imported"], 0)
                self.assertEqual(res_dup["skipped"], 1)

    def test_enqueue_batch_import_and_delete_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            import_dir = Path(tmpdir)

            with self.open_session("input.db") as session:
                ConfigurationEntryService(session=session).update(
                    {"data_import_path": str(import_dir)}
                )
                session.commit()

                svc = ImportService(session=session)
                queued = svc.enqueue_batch_import(
                    records=[{"link": "https://example.com/queued"}],
                    target="links",
                )
                session.commit()

                self.assertIsNotNone(queued["job_id"])
                self.assertEqual(queued["job_type"], JOB_IMPORT_DATA)
                self.assertEqual(queued["count"], 1)
                self.assertTrue((import_dir / queued["file"]).is_file())

                job = (
                    session.query(BackgroundJob).filter_by(id=queued["job_id"]).first()
                )
                self.assertIsNotNone(job)
                self.assertEqual(job.job, JOB_IMPORT_DATA)

                deleted = svc.delete_import_file(queued["file"])
                self.assertTrue(deleted["ok"])
                self.assertFalse((import_dir / queued["file"]).exists())
