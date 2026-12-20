from sqlalchemy import func, select

from linkarchivetools.model import BackgroundJobHistory

from ..dbtestcase import DbTestCase


class BackgroundJobHistoryTest(DbTestCase):
    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        with self.open_session("input.db") as session:
            count = session.scalar(
                select(func.count()).select_from(BackgroundJobHistory)
            )
            self.assertEqual(count, 0)
