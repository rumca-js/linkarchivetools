from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.model import (
   DbConnection,
   SearchViewService,
)
from linkarchivetools.utils.reflected import (
   ReflectedEntryTable,
)

from .dbtestcase import DbTestCase


class SearchViewTest(DbTestCase):
    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")

        controller = SearchViewService(connection=connection)
        controller.truncate()

        self.assertEqual(controller.count(), 0)

    def test_add(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")

        controller = SearchViewService(connection=connection)
        controller.truncate()

        self.assertEqual(controller.count(), 0)

        view_id = controller.add()
        self.assertTrue(view_id is not None)

    def test_get(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")

        controller = SearchViewService(connection=connection)
        controller.truncate()
        self.assertEqual(controller.count(), 0)

        view_id = controller.get()
        self.assertTrue(view_id is not None)

    def test_session_usage(self):
        self.create_db("input.db")
        self.clean_out()

        engine = create_engine("sqlite:///input.db")
        with Session(engine) as session:
            controller = SearchViewService(session=session)
            controller.truncate()
            view = controller.get()
            session.commit()

            self.assertIsNotNone(view)
            self.assertEqual(view.name, "default")
            self.assertEqual(controller.count(), 1)
            self.assertEqual(controller.get(id=view.id).id, view.id)
