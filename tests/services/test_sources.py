from linkarchivetools.services import SourceDataService, Sources

from ..dbtestcase import DbTestCase


class SourcesTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()
            self.assertEqual(sources.count(), 0)

    def test_set(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            source_id = sources.set(source_url="https://google.com")
            self.assertIsNotNone(source_id)
            self.assertEqual(sources.count(), 1)
            self.assertIsNotNone(sources.get(source_id))

    def test_set__title(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            source_id = sources.set(
                source_url="https://google.com",
                source_properties={"title": "Googly Title"},
            )
            self.assertIsNotNone(source_id)
            self.assertEqual(sources.count(), 1)

            source = sources.get(source_id)
            self.assertIsNotNone(source)
            self.assertEqual(source.title, "Googly Title")

    def test_set__source_type(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            source_id = sources.set(
                source_url="https://google.com", source_type="RSS"
            )
            self.assertIsNotNone(source_id)
            self.assertEqual(sources.count(), 1)

            source = sources.get(source_id)
            self.assertIsNotNone(source)
            self.assertEqual(source.source_type, "RSS")

    def test_delete(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            source_id = sources.set(
                source_url="https://google.com", source_properties={}
            )
            self.assertIsNotNone(source_id)
            sources.delete(id=source_id)

    def test_enable(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            source_id = sources.set(source_url="https://google.com")
            self.assertIsNotNone(source_id)
            self.assertEqual(sources.count(), 1)

            source = sources.get(source_id)
            self.assertIsNotNone(source)

            sources.disable(source)
            sources.enable(source)

            source = sources.get(source_id)
            self.assertTrue(source.enabled)

    def test_disable(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            source_id = sources.set(source_url="https://google.com")
            self.assertIsNotNone(source_id)
            self.assertEqual(sources.count(), 1)

            source = sources.get(source_id)
            self.assertIsNotNone(source)

            sources.disable(source)

            source = sources.get(source_id)
            self.assertFalse(source.enabled)

    def test_error(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            sources.truncate()

            sd_controller = SourceDataService(session=session)
            self.assertEqual(sd_controller.count(), 0)

            source_id = sources.set(source_url="https://google.com")
            self.assertIsNotNone(source_id)
            self.assertEqual(sources.count(), 1)

            source = sources.get(source_id)
            self.assertIsNotNone(source)

            sources.error(source)
            self.assertEqual(sd_controller.count(), 1)

    def test_session_usage(self):
        with self.open_session("input.db") as session:
            sources = Sources(session=session)
            source_id = sources.set(
                "https://example.com", {"title": "Example"}, source_type="RSS"
            )
            session.commit()

            self.assertEqual(sources.count(), 1)
            source = sources.get(source_id)
            sources.disable(source)
            sources.error(source)
            session.commit()

            self.assertFalse(sources.get(source_id).enabled)
            sources.delete(source_id)
            session.commit()
            self.assertEqual(sources.count(), 0)
