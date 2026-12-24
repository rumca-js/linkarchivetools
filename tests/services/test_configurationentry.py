from pathlib import Path

import os
from pathlib import Path
from unittest.mock import patch

from linkarchivetools.services import ConfigurationEntryService
from linkarchivetools.dbupdate import DbUpdate

from ..dbtestcase import DbTestCase


class ConfigurationEntryTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            controller.truncate()
            self.assertEqual(controller.count(), 0)

    def test_constructor__new(self):
        path = Path("test.db")
        path.touch()

        db_update = DbUpdate(db="test.db")
        db_update.create_tables()
        db_update.close()

        with self.open_session("test.db") as session:
            controller = ConfigurationEntryService(session=session)
            controller.truncate()
            self.assertEqual(controller.count(), 0)

    def test_get_and_update_with_session(self):
        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            controller.truncate()
            self.assertEqual(controller.count(), 0)

            entry = controller.get()
            self.assertIsNotNone(entry.id)
            self.assertEqual(controller.count(), 1)

            controller.update(
                {"track_user_navigation": False, "instance_title": "Init"}
            )

        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            entry = controller.get()
            self.assertFalse(entry.track_user_navigation)
            self.assertEqual(entry.instance_title, "Init")

            controller.update(
                {"track_user_navigation": True, "instance_title": "Archive"}
            )

        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            entry = controller.get()
            self.assertTrue(entry.track_user_navigation)
            self.assertEqual(entry.instance_title, "Archive")
            self.assertEqual(controller.get(entry.id).id, entry.id)

    def test_to_dict_presets_display_alphas_and_feature_flags(self):
        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            controller.truncate()

            as_dict = controller.to_dict()
            self.assertIn("instance_title", as_dict)

            controller.apply_preset("search-engine")
            self.assertEqual(
                controller.get_display_type(),
                ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
            )

            controller.apply_preset("gallery")
            self.assertEqual(
                controller.get_display_type(),
                ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
            )

            controller.apply_preset("news")
            self.assertEqual(
                controller.get_display_type(),
                ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
            )

            with self.assertRaises(ValueError):
                controller.apply_preset("nonexistent")

            self.assertEqual(
                controller.get_display_style(),
                ConfigurationEntryService.DISPLAY_STYLE_DARK,
            )
            self.assertEqual(controller.get_alphas(), (0.6, 0.6))

            flags = controller.get_feature_flags()
            self.assertIn("enable_crawling", flags)

            name, state = controller.set_feature_flag("crawling", True)
            self.assertEqual(name, "enable_crawling")
            self.assertTrue(state)

            name, state = controller.set_feature_flag("enable_crawling")
            self.assertEqual(name, "enable_crawling")
            self.assertFalse(state)

            with self.assertRaises(ValueError):
                controller.set_feature_flag("unknown_flag", True)

    def test_import_and_export_dir_fallback_to_env(self):
        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            controller.update({"data_import_path": "", "data_export_path": ""})

            with patch.dict(os.environ, {}, clear=True):
                self.assertIsNone(controller.get_import_dir())
                self.assertIsNone(controller.get_export_dir())
                self.assertEqual(
                    controller.get_import_dir(default="import"),
                    Path("import").resolve(),
                )

            with patch.dict(
                os.environ,
                {
                    "YAFR_IMPORT_DIR": "/tmp/yafr_in",
                    "YAFR_EXPORT_DIR": "/tmp/yafr_out",
                },
                clear=True,
            ):
                self.assertEqual(
                    controller.get_import_dir(), Path("/tmp/yafr_in").resolve()
                )
                self.assertEqual(
                    controller.get_export_dir(), Path("/tmp/yafr_out").resolve()
                )

            with patch.dict(
                os.environ,
                {
                    "LINKARCHIVETOOLS_IMPORT_DIR": "/tmp/lat_in",
                    "YAFR_IMPORT_DIR": "/tmp/yafr_in",
                    "LINKARCHIVETOOLS_EXPORT_DIR": "/tmp/lat_out",
                    "YAFR_EXPORT_DIR": "/tmp/yafr_out",
                },
                clear=True,
            ):
                self.assertEqual(
                    controller.get_import_dir(), Path("/tmp/lat_in").resolve()
                )
                self.assertEqual(
                    controller.get_export_dir(), Path("/tmp/lat_out").resolve()
                )

                # DB value overrides env
                controller.update(
                    {
                        "data_import_path": "/tmp/db_in",
                        "data_export_path": "/tmp/db_out",
                    }
                )
                self.assertEqual(
                    controller.get_import_dir(), Path("/tmp/db_in").resolve()
                )
                self.assertEqual(
                    controller.get_export_dir(), Path("/tmp/db_out").resolve()
                )

    def test_update_coercion_and_reset_defaults(self):
        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            controller.update(
                {
                    "sources_refresh_period": "7200",
                    "enable_crawling": "true",
                    "debug_mode": "true",
                    "unknown_key": "ignored",
                }
            )
            entry = controller.get()
            self.assertEqual(entry.sources_refresh_period, 7200)
            self.assertTrue(entry.enable_crawling)
            self.assertTrue(entry.debug_mode)

            controller.reset_defaults()
            entry = controller.get()
            self.assertEqual(entry.sources_refresh_period, 3600)
            self.assertFalse(entry.enable_crawling)
            self.assertFalse(entry.debug_mode)
