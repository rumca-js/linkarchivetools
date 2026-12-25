from datetime import datetime, timedelta

from linkarchivetools.services import SourceDataService, SourceService

from ..dbtestcase import DbTestCase


class SourceDataTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def _create_source_and_service(
        self, session, source_url="https://google.com", source_properties=None
    ):
        sources = SourceService(session=session)
        sources.truncate()

        source_id = sources.set(
            source_url=source_url, source_properties=source_properties or {}
        )
        self.assertIsNotNone(source_id)

        source = sources.get(source_id)
        self.assertIsNotNone(source)
        self.assertEqual(sources.count(), 1)

        sc_controller = SourceDataService(session=session)
        sc_controller.truncate()
        return source, sc_controller

    def test_constructor(self):
        with self.open_session("input.db") as session:
            sources = SourceService(session=session)
            sources.truncate()

            sc_controller = SourceDataService(session=session)
            sc_controller.truncate()

            self.assertEqual(sources.count(), 0)
            self.assertEqual(sc_controller.count(), 0)

    def test_mark_read(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(session)

            sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)

            sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)

    def test_is_update_needed_no_source_data(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(session)
            self.assertTrue(sc_controller.is_update_needed(source))

    def test_is_update_needed__false__immediately_after_read(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(session)
            sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)
            self.assertFalse(sc_controller.is_update_needed(source))

    def test_is_update_needed__true_data(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(session)
            data_id = sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)

            data = sc_controller.get(data_id)
            data.date_fetched = datetime.now() - timedelta(seconds=7200)
            sc_controller._finish_write()

            self.assertTrue(sc_controller.is_update_needed(source))

    def test_is_update_needed__false_it_was_fetched(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(
                session, source_properties={"fetch_period": 3600}
            )
            data_id = sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)

            data = sc_controller.get(data_id)
            data.date_fetched = datetime.now() - timedelta(seconds=1800)
            data.date_successful_fetch = datetime.now() - timedelta(seconds=1800)
            sc_controller._finish_write()

            self.assertFalse(sc_controller.is_update_needed(source))

    def test_is_update_needed__true_it_was_not_fetched_successfully(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(
                session, source_properties={"fetch_period": 3600}
            )
            data_id = sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)

            data = sc_controller.get(data_id)
            data.date_fetched = datetime.now() - timedelta(seconds=1800)
            data.date_successful_fetch = None
            sc_controller._finish_write()

            self.assertTrue(sc_controller.is_update_needed(source))

    def test_get_update_seconds(self):
        with self.open_session("input.db") as session:
            source, sc_controller = self._create_source_and_service(session)
            sc_controller.mark_read(source)
            self.assertEqual(sc_controller.count(), 1)

            seconds = sc_controller.get_update_seconds(source=source)
            self.assertGreaterEqual(seconds, 0)
