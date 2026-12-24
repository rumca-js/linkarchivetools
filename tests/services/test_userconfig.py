from linkarchivetools.services import UserConfigService

from ..dbtestcase import DbTestCase


class UserConfigTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)
            self.assertEqual(configs.count(), 0)

    def test_add_user_and_config(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)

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
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)
            self.assertIsNone(configs.add_config(9999))
            self.assertEqual(configs.count(), 0)

    def test_session_usage(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)
            user_id = configs.add_user(username="bob", password="pw")
            config_id = configs.add_config(user_id)
            session.commit()

            self.assertIsNotNone(user_id)
            self.assertIsNotNone(config_id)
            self.assertEqual(configs.count(), 1)
            self.assertEqual(configs.get_config(user_id).username, "bob")

    def test_get_default_user(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)

            default_user = configs.get_default_user()
            self.assertIsNotNone(default_user)
            self.assertEqual(default_user.username, UserConfigService.DEFAULT)
            self.assertEqual(configs.count(), 1)
            self.assertIsNotNone(configs.get_config(default_user.id))

            same_user = configs.get_default_user()
            self.assertEqual(same_user.id, default_user.id)
            self.assertEqual(configs.count(), 1)

    def test_get_default_config(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)

            default_config = configs.get_default_config()
            self.assertIsNotNone(default_config)
            self.assertEqual(default_config.username, UserConfigService.DEFAULT)
            self.assertEqual(configs.count(), 1)

            same_config = configs.get_default_config()
            self.assertEqual(same_config.id, default_config.id)
            self.assertEqual(configs.count(), 1)

    def test_get_default_config_creates_missing_config(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)
            configs.add_user(username=UserConfigService.DEFAULT)
            self.assertEqual(configs.count(), 0)

            default_config = configs.get_default_config()
            self.assertIsNotNone(default_config)
            self.assertEqual(default_config.username, UserConfigService.DEFAULT)
            self.assertEqual(configs.count(), 1)

    def test_to_dict_update_and_coercion(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)
            data = configs.to_dict()
            self.assertEqual(data["username"], UserConfigService.DEFAULT)

            updated = configs.update(
                {
                    "links_per_page": "40",
                    "show_icons": "false",
                    "entries_visit_alpha": "0.75",
                    "unknown_field": "ignored",
                }
            )
            self.assertEqual(updated.links_per_page, 40)
            self.assertFalse(updated.show_icons)
            self.assertAlmostEqual(updated.entries_visit_alpha, 0.75)

    def test_style_type_presets_and_reset(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)

            configs.set_display_style("style-light")
            self.assertEqual(configs.get_display_style(), "style-light")
            with self.assertRaises(ValueError):
                configs.set_display_style("invalid-style")

            configs.set_display_type("compact")
            self.assertEqual(configs.get_display_type(), "compact")
            with self.assertRaises(ValueError):
                configs.set_display_type("invalid-type")

            configs.apply_preset("search-engine")
            self.assertEqual(configs.get_display_type(), "search-engine")
            self.assertFalse(configs.get_default_config().show_icons)

            configs.apply_preset("news")
            self.assertEqual(configs.get_display_type(), "content-centric")

            with self.assertRaises(ValueError):
                configs.apply_preset("unknown-preset")

            configs.reset_defaults()
            self.assertEqual(configs.get_display_style(), "style-dark")
            self.assertEqual(configs.get_display_type(), "gallery")
            self.assertEqual(configs.get_default_config().links_per_page, 25)
            self.assertEqual(configs.get_alphas(), (0.6, 0.4))

    def test_user_scoped_methods_missing_user_raises(self):
        with self.open_session("input.db") as session:
            configs = UserConfigService(session=session)
            with self.assertRaises(ValueError):
                configs.to_dict(user_id=9999)
