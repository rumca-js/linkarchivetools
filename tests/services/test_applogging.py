from linkarchivetools.services import AppLoggingService

from ..dbtestcase import DbTestCase


class AppLoggingTest(DbTestCase):
    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            logs = AppLoggingService(session=session)
            self.assertEqual(logs.count(), 0)
