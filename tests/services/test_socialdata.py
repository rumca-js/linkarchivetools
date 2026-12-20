from linkarchivetools.services import SocialDataService

from ..dbtestcase import DbTestCase


class SocialDataTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            socialdata = SocialDataService(session=session)
            socialdata.truncate()
            self.assertEqual(socialdata.count(), 0)

    def test_add(self):
        with self.open_session("input.db") as session:
            entry = self.add_entry(session)

            socialdata = SocialDataService(session=session)
            socialdata.truncate()
            socialdata.add(entry.id, {})
            self.assertEqual(socialdata.count(), 1)

    def test_update_delete_and_session(self):
        with self.open_session("input.db") as session:
            entry = self.add_entry(session)

            socialdata = SocialDataService(session=session)
            socialdata.add(entry.id, {"thumbs_up": 5})
            socialdata.add(entry.id, {"thumbs_up": 10})
            socialdata.add(99999, {"thumbs_up": 1})
            session.commit()

            self.assertEqual(socialdata.count(), 2)
            self.assertEqual(socialdata.get(entry.id).thumbs_up, 10)

            socialdata.cleanup()
            session.commit()
            self.assertEqual(socialdata.count(), 1)

            socialdata.delete(entry.id)
            session.commit()
            self.assertEqual(socialdata.count(), 0)
