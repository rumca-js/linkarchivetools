from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.model import (
   DbConnection,
   SocialDataService,
   Entries,
)
from linkarchivetools.utils.reflected import (
   ReflectedEntryTable,
)

from .dbtestcase import DbTestCase


class SocialDataTest(DbTestCase):
    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")

        socialdata = SocialDataService(connection=connection)
        socialdata.truncate()

        self.assertEqual(socialdata.count(), 0)

    def test_add(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")

        entries = Entries(connection=connection)
        entries.truncate()

        entry_json_data = {}
        entry_json_data["link"] = "https://google.com"
        entry_id = entries.add(entry_json_data)

        self.assertEqual(entries.count(), 1)
        self.assertTrue(entry_id is not None)

        socialdata = SocialDataService(connection=connection)
        socialdata.truncate()

        social_data_json = {}

        socialdata.add(entry_id, social_data_json)

        self.assertEqual(socialdata.count(), 1)

    def test_update_delete_and_session(self):
        self.create_db("input.db")
        self.clean_out()

        entries = Entries(connection=DbConnection("input.db"))
        entries.truncate()
        entry_id = entries.add({"link": "https://google.com"})

        engine = create_engine("sqlite:///input.db")
        with Session(engine) as session:
            socialdata = SocialDataService(session=session)
            socialdata.add(entry_id, {"thumbs_up": 5})
            socialdata.add(entry_id, {"thumbs_up": 10})
            socialdata.add(99999, {"thumbs_up": 1})
            session.commit()

            self.assertEqual(socialdata.count(), 2)
            self.assertEqual(socialdata.get(entry_id).thumbs_up, 10)

            socialdata.cleanup()
            session.commit()
            self.assertEqual(socialdata.count(), 1)

            socialdata.delete(entry_id)
            session.commit()
            self.assertEqual(socialdata.count(), 0)
