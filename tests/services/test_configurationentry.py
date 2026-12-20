from pathlib import Path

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

            controller.update({"track_user_navigation": False, "instance_title": "Init"})

        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            entry = controller.get()
            self.assertFalse(entry.track_user_navigation)
            self.assertEqual(entry.instance_title, "Init")

            controller.update({"track_user_navigation": True, "instance_title": "Archive"})

        with self.open_session("input.db") as session:
            controller = ConfigurationEntryService(session=session)
            entry = controller.get()
            self.assertTrue(entry.track_user_navigation)
            self.assertEqual(entry.instance_title, "Archive")
            self.assertEqual(controller.get(entry.id).id, entry.id)
