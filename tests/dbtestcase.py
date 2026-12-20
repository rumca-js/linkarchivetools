import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.services import Entries, UserConfigService
from linkarchivetools.dbupdate import DbUpdate

from linkarchivetools.utils.reflected import (
   ReflectedEntryTable,
   ReflectedEntryCompactedTags,
   ReflectedSocialData,
   ReflectedGenericTable,
)


class DbTestCase(unittest.TestCase):
    def create_db(self, file_name):
        self.create_clean_db(file_name)

    def create_clean_db(self, file_name):
        path = Path(file_name)
        if path.exists():
            path.unlink()
            path.touch()
        else:
            path.touch()

        db_update = DbUpdate(db=file_name)
        db_update.create_tables()

    def truncate_table(self, file_name, table_name):
        engine = create_engine(f"sqlite:///{file_name}")
        with engine.connect() as connection:
            table = ReflectedGenericTable(engine=engine, connection=connection, table_name="user")
            table.truncate()

    def clean_out(self):
        file_name = "output.db"

        path = Path(file_name)
        if path.exists():
            path.unlink()

        wal_path = Path(f"{file_name}-wal")
        if wal_path.exists():
            wal_path.unlink()

        shm_path = Path(f"{file_name}-shm")
        if shm_path.exists():
            shm_path.unlink()

    def add_entry_with_tags(self, file_name):
        engine = create_engine(f"sqlite:///{file_name}")
        with engine.connect() as connection:
            data = self.get_default_entry_data(url="https://youtube.com/channel/12345678")
            table = ReflectedEntryTable(engine=engine, connection=connection)
            entry_id = table.insert_json(data)

            data = {}
            data["entry_id"] = entry_id
            data["tag"] = "test tag"

            table = ReflectedEntryCompactedTags(engine=engine, connection=connection)
            table.insert_json_data(data)

            data = {}
            data["entry_id"] = entry_id
            data["stars"] = 123
            data["followers_count"] = 123
            data["date_updated"] = datetime.now()

            table = ReflectedSocialData(engine=engine, connection=connection)
            table.insert_json_data(data)

            data = self.get_default_entry_data(url="https://google.com")
            table = ReflectedEntryTable(engine=engine, connection=connection)
            entry_id = table.insert_json(data)

            return entry_id

    def add_entry_with_tags2(self, file_name):
        engine = create_engine(f"sqlite:///{file_name}")
        with engine.connect() as connection:
            data = self.get_default_entry_data(url="https://youtube.com/channel/123456789")
            table = ReflectedEntryTable(engine=engine, connection=connection)
            entry_id = table.insert_json(data)

            data = {}
            data["entry_id"] = entry_id
            data["tag"] = "test tag"

            table = ReflectedEntryCompactedTags(engine=engine, connection=connection)
            table.insert_json_data(data)

            data = {}
            data["entry_id"] = entry_id
            data["stars"] = 123
            data["followers_count"] = 123
            data["date_updated"] = datetime.now()

            table = ReflectedSocialData(engine=engine, connection=connection)
            table.insert_json_data(data)

            data = self.get_default_entry_data(url="https://linkedin.com")
            table = ReflectedEntryTable(engine=engine, connection=connection)
            entry_id = table.insert_json(data)

            return entry_id

    def get_default_entry_data(self, url):
        data = {}
        data["link"] = url
        data["title"] = "Test title"
        data["manual_status_code"] = 0
        data["source_url"] = ""
        data["permanent"] = False
        data["bookmarked"] = False
        data["status_code"] = 200
        data["contents_type"] = 0
        data["page_rating_contents"] = 0
        data["page_rating_visits"] = 0
        data["page_rating_votes"] = 80
        data["page_rating"] = 0
        return data

    @contextmanager
    def open_session(self, file_name="input.db", commit=True):
        """Yield a SQLAlchemy Session for ``file_name``, committing and disposing on exit."""
        engine = create_engine(f"sqlite:///{file_name}")
        try:
            with Session(engine) as session:
                yield session
                if commit:
                    session.commit()
        finally:
            engine.dispose()

    def add_entry(self, session, link="https://google.com", **extra):
        """Insert an entry via ``Entries`` service and return the ORM instance."""
        entries = Entries(session=session)
        entry_json = {"link": link, **extra}
        new_id = entries.add(entry_json=entry_json)
        self.assertIsNotNone(new_id)
        return entries.get(id=new_id)

    def add_user(self, file_name, username="testuser", password="testpassword"):
        with self.open_session(file_name) as session:
            config = UserConfigService(session=session)
            user_id = config.add_user(username, password)
            config.add_config(user_id)
            return user_id
