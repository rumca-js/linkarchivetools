from linkarchivetools.services import SearchViewService

from ..dbtestcase import DbTestCase


class SearchViewTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            controller = SearchViewService(session=session)
            controller.truncate()
            self.assertEqual(controller.count(), 0)

    def test_add(self):
        with self.open_session("input.db") as session:
            controller = SearchViewService(session=session)
            controller.truncate()
            self.assertEqual(controller.count(), 0)

            view_id = controller.add()
            self.assertIsNotNone(view_id)

    def test_get(self):
        with self.open_session("input.db") as session:
            controller = SearchViewService(session=session)
            controller.truncate()
            self.assertEqual(controller.count(), 0)

            view = controller.get()
            self.assertIsNotNone(view)

    def test_session_usage(self):
        with self.open_session("input.db") as session:
            controller = SearchViewService(session=session)
            controller.truncate()
            view = controller.get()
            session.commit()

            self.assertIsNotNone(view)
            self.assertEqual(view.name, "default")
            self.assertEqual(controller.count(), 1)
            self.assertEqual(controller.get(id=view.id).id, view.id)
