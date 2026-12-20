from datetime import datetime
from sqlalchemy import select

from ..model.definitions import User, UserConfig
from .ormservice import OrmService


class UserConfigService(OrmService):
    model_class = UserConfig

    DEFAULT = "default"

    def get_user(self, user_id):
        return self.session.get(User, user_id)

    def get_default_user(self):
        user = self.session.scalar(
            select(User).where(User.username == self.DEFAULT).limit(1)
        )
        if not user:
            user_id = self.add_user(username=self.DEFAULT)
            self.add_config(user_id)
            user = self.get_user(user_id)
        return user

    def get_config(self, user_id):
        return self.session.scalar(
            select(UserConfig).where(UserConfig.user_id == user_id).limit(1)
        )

    def get_default_config(self):
        user = self.get_default_user()
        config = self.get_config(user.id)
        if not config:
            self.add_config(user.id)
            config = self.get_config(user.id)
        return config

    def add_config(self, user_id):
        user = self.get_user(user_id)
        if not user:
            return None

        config = UserConfig(
            username=user.username,
            karma=0,
            birth_date=None,
            display_style="",
            display_type="",
            show_icons=True,
            small_icons=False,
            thumbnails_as_icons=False,
            entries_direct_links=False,
            highlight_bookmarks=False,
            click_behavior_modal_window=False,
            links_per_page=0,
            sources_per_page=0,
            debug_mode=False,
            user_id=user_id,
        )
        self.session.add(config)
        self._finish_write()
        return config.id

    def add_user(self, username="testuser", password="testpassword"):
        user = User(
            username=username,
            password=password,
            first_name="",
            last_name="",
            email="testemail@test.com",
            is_superuser=False,
            is_staff=False,
            is_active=True,
            date_joined=datetime.now(),
        )
        self.session.add(user)
        self._finish_write()
        return user.id
