from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from linkarchivetools.model import (
    DbConnection,
    UserConfigService,
)

from .dbtestcase import DbTestCase


class UserConfigTest(DbTestCase):
    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")

        configs = UserConfigService(connection=connection)
        self.assertEqual(configs.count(), 0)

    def test_add_user_and_config(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")
        configs = UserConfigService(connection=connection)

        user_id = configs.add_user(username="alice", password="secret")
        self.assertIsNotNone(user_id)

        user = configs.get_user(user_id)
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "alice")
        self.assertEqual(user.password, "secret")

        config_id = configs.add_config(user_id)
        self.assertIsNotNone(config_id)
        self.assertEqual(configs.count(), 1)

        config = configs.get_config(user_id)
        self.assertIsNotNone(config)
        self.assertEqual(config.user_id, user_id)
        self.assertEqual(config.username, "alice")
        self.assertTrue(config.show_icons)
        self.assertFalse(config.debug_mode)

    def test_add_config_missing_user(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")
        configs = UserConfigService(connection=connection)

        self.assertIsNone(configs.add_config(9999))
        self.assertEqual(configs.count(), 0)

    def test_session_usage(self):
        self.create_db("input.db")
        self.clean_out()

        engine = create_engine("sqlite:///input.db")
        with Session(engine) as session:
            configs = UserConfigService(session=session)
            user_id = configs.add_user(username="bob", password="pw")
            config_id = configs.add_config(user_id)
            session.commit()

            self.assertIsNotNone(user_id)
            self.assertIsNotNone(config_id)
            self.assertEqual(configs.count(), 1)
            self.assertEqual(configs.get_config(user_id).username, "bob")

    def test_get_default_user(self):
        self.create_db("input.db")
        self.clean_out()

        connection = DbConnection("input.db")
        configs = UserConfigService(connection=connection)

        default_user = configs.get_default_user()
        self.assertIsNotNone(default_user)
        self.assertEqual(default_user.username, UserConfigService.DEFAULT)
        self.assertEqual(configs.count(), 1)
        self.assertIsNotNone(configs.get_config(default_user.id))

        same_user = configs.get_default_user()
        self.assertEqual(same_user.id, default_user.id)
        self.assertEqual(configs.count(), 1)
