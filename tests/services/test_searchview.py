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

    def test_create_update_delete_and_default_switching(self):
        with self.open_session("input.db") as session:
            service = SearchViewService(session=session)
            service.truncate()

            with self.assertRaises(ValueError):
                service.create_view({"name": "   "})

            v1 = service.create_view(
                {
                    "name": "Bookmarks",
                    "default": "true",
                    "priority": "5",
                    "filter_statement": "bookmarked = true",
                    "order_by": "-date_published",
                }
            )
            self.assertTrue(v1.default)
            self.assertEqual(v1.priority, 5)

            with self.assertRaises(ValueError):
                service.create_view({"name": "Bookmarks"})

            v2 = service.create_view({"name": "Recent", "default": True, "priority": 1})
            session.refresh(v1)
            self.assertFalse(v1.default)
            self.assertTrue(v2.default)

            with self.assertRaises(ValueError):
                service.update_view(v2.id, {"name": "Bookmarks"})

            updated = service.update_view(
                v1.id, {"name": "All Bookmarks", "priority": 2}
            )
            self.assertEqual(updated.name, "All Bookmarks")
            self.assertEqual(updated.priority, 2)

            service.set_default(v1.id)
            session.refresh(v2)
            self.assertTrue(v1.default)
            self.assertFalse(v2.default)

            as_dict = SearchViewService.to_dict(v1)
            self.assertEqual(as_dict["name"], "All Bookmarks")
            self.assertTrue(as_dict["default"])

            self.assertTrue(service.delete_view(v2.id))
            with self.assertRaises(ValueError):
                service.delete_view(9999)

