from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from linkarchivetools.model import (
    DataExport,
    LinkDataModel,
)
from linkarchivetools.services import (
    ConfigurationEntryService,
    DataExportService,
)

from ..dbtestcase import DbTestCase


class DataExportServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def _make_config(
        self,
        export_data="notime",
        local_path=".",
        export_type="local",
        export_entries=True,
        format_json=True,
        export_entries_bookmarks=False,
        export_entries_permanents=False,
        **extra,
    ):
        return DataExport(
            enabled=True,
            export_type=export_type,
            export_data=export_data,
            local_path=local_path,
            remote_path="",
            export_entries=export_entries,
            format_json=format_json,
            export_entries_bookmarks=export_entries_bookmarks,
            export_entries_permanents=export_entries_permanents,
            **extra,
        )

    def _seed_entries(self, session):
        e1 = LinkDataModel(
            link="https://example.com/1",
            source_url="https://example.com",
            title="One",
            bookmarked=True,
            permanent=False,
            date_published=datetime(2024, 3, 15, 10, 0, tzinfo=timezone.utc),
        )
        e2 = LinkDataModel(
            link="https://example.com/2",
            source_url="https://example.com",
            title="Two",
            bookmarked=False,
            permanent=True,
            date_created=datetime(2025, 11, 2, 8, 30, tzinfo=timezone.utc),
        )
        e3 = LinkDataModel(
            link="https://example.com/3",
            source_url="https://example.com",
            title="Three",
            bookmarked=False,
            permanent=False,
        )
        session.add_all([e1, e2, e3])
        session.flush()
        return [e1, e2, e3]

    def test_notime_export_empty_and_batched(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with self.open_session("input.db") as session:
                service = DataExportService(session=session)
                cfg = self._make_config(export_data="notime", local_path="empty")
                summary = service.run_export(cfg, export_root=root)

                self.assertEqual(summary["exported"], 0)
                self.assertEqual(summary["files_written"], 1)
                self.assertEqual(summary["buckets"], ["."])
                empty_file = root / "empty" / "entries.json"
                self.assertTrue(empty_file.exists())
                self.assertEqual(json.loads(empty_file.read_text(encoding="utf-8")), [])

                self._seed_entries(session)
                cfg_all = self._make_config(export_data="notime", local_path="all")
                summary_all = service.run_export(
                    cfg_all, export_root=root, batch_size=1
                )

                self.assertEqual(summary_all["exported"], 3)
                self.assertEqual(summary_all["files_written"], 1)
                data = json.loads(
                    (root / "all" / "entries.json").read_text(encoding="utf-8")
                )
                self.assertEqual(
                    [item["link"] for item in data],
                    [
                        "https://example.com/1",
                        "https://example.com/2",
                        "https://example.com/3",
                    ],
                )

    def test_yearly_and_daily_exports(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with self.open_session("input.db") as session:
                self._seed_entries(session)
                service = DataExportService(session=session)

                yearly = service.run_export(
                    self._make_config(export_data="yearly", local_path="yearly"),
                    export_root=root,
                )
                self.assertEqual(yearly["exported"], 3)
                self.assertEqual(yearly["files_written"], 3)
                self.assertEqual(yearly["buckets"], ["2024", "2025", "unknown"])
                self.assertTrue((root / "yearly" / "2024" / "entries.json").exists())
                self.assertTrue((root / "yearly" / "2025" / "entries.json").exists())
                self.assertTrue((root / "yearly" / "unknown" / "entries.json").exists())

                daily = service.run_export(
                    self._make_config(export_data="daily", local_path="daily"),
                    export_root=root,
                )
                self.assertEqual(daily["exported"], 3)
                self.assertEqual(daily["files_written"], 3)
                self.assertEqual(
                    daily["buckets"],
                    ["2024/03/2024-03-15", "2025/11/2025-11-02", "unknown"],
                )
                self.assertTrue(
                    (root / "daily" / "2024/03/2024-03-15" / "entries.json").exists()
                )
                self.assertTrue(
                    (root / "daily" / "2025/11/2025-11-02" / "entries.json").exists()
                )
                self.assertTrue((root / "daily" / "unknown" / "entries.json").exists())

    def test_bookmark_and_permanent_filters(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with self.open_session("input.db") as session:
                self._seed_entries(session)
                service = DataExportService(session=session)

                bm = service.run_export(
                    self._make_config(local_path="bm", export_entries_bookmarks=True),
                    export_root=root,
                )
                self.assertEqual(bm["exported"], 1)

                perm = service.run_export(
                    self._make_config(
                        local_path="perm", export_entries_permanents=True
                    ),
                    export_root=root,
                )
                self.assertEqual(perm["exported"], 1)

                both = service.run_export(
                    self._make_config(
                        local_path="both",
                        export_entries_bookmarks=True,
                        export_entries_permanents=True,
                    ),
                    export_root=root,
                )
                self.assertEqual(both["exported"], 2)

    def test_configuration_entry_export_root_fallback_and_id_lookup(self):
        with self.open_session("input.db") as session:
            service = DataExportService(session=session)
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError):
                    service.get_export_root()
            with self.assertRaises(ValueError):
                service.run_export(999999)

            with tempfile.TemporaryDirectory() as tmpdir:
                with patch.dict(os.environ, {"YAFR_EXPORT_DIR": tmpdir}, clear=True):
                    self.assertEqual(service.get_export_root(), Path(tmpdir).resolve())

        with tempfile.TemporaryDirectory() as tmpdir:
            with self.open_session("input.db") as session:
                ConfigurationEntryService(session=session).update(
                    {"data_export_path": tmpdir}
                )
                self._seed_entries(session)
                service = DataExportService(session=session)
                cfg = self._make_config(export_data="notime", local_path="sub")
                session.add(cfg)
                session.flush()

                summary = service.run_export(cfg.id)
                self.assertEqual(summary["exported"], 3)
                self.assertTrue((Path(tmpdir) / "sub" / "entries.json").exists())

                listed = service.list_export_entries()
                paths = [item["path"] for item in listed]
                self.assertIn("sub", paths)
                self.assertIn("sub/entries.json", paths)

    def test_validation_and_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with self.open_session("input.db") as session:
                service = DataExportService(session=session)

                with self.assertRaises(ValueError):
                    service.resolve_export_path("../escape", export_root=root)

                with self.assertRaises(ValueError):
                    service.validate_config(self._make_config(export_type="remote"))
                with self.assertRaises(ValueError):
                    service.validate_config(self._make_config(export_data="weekly"))
                with self.assertRaises(ValueError):
                    service.validate_config(self._make_config(format_json=False))
                with self.assertRaises(ValueError):
                    service.validate_config(self._make_config(export_entries=False))

                warnings = service.validate_config(
                    self._make_config(output_zip=True, format_md=True)
                )
                self.assertEqual(len(warnings), 2)
