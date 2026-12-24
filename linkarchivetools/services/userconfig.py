from datetime import datetime
import logging
from typing import Any, Dict, Optional, Tuple
from sqlalchemy import select

from ..model.definitions import User, UserConfig
from .configurationentry import ConfigurationEntryService
from .ormservice import OrmService

logger = logging.getLogger(__name__)


def _coerce_column_value(column: Any, value: Any) -> Any:
    """Coerce a raw value to match the SQLAlchemy column type."""
    col_type = str(column.type)
    if "BOOLEAN" in col_type:
        if isinstance(value, str):
            return value.lower() in ("true", "1", "yes", "on", "t")
        return bool(value)
    if "INTEGER" in col_type:
        return int(value)
    if "FLOAT" in col_type:
        return float(value)
    return str(value) if value is not None else ""


class UserConfigService(OrmService):
    model_class = UserConfig

    DEFAULT = "default"

    USER_CONFIG_DEFAULTS: Dict[str, Any] = {
        "time_zone": -100,
        "display_style": ConfigurationEntryService.DISPLAY_STYLE_DARK,
        "display_type": ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
        "show_icons": True,
        "small_icons": False,
        "thumbnails_as_icons": True,
        "entries_direct_links": False,
        "highlight_bookmarks": True,
        "click_behavior_modal_window": True,
        "links_per_page": 25,
        "sources_per_page": 25,
        "entries_visit_alpha": 0.6,
        "entries_dead_alpha": 0.4,
    }

    VALID_DISPLAY_STYLES = (
        ConfigurationEntryService.DISPLAY_STYLE_DARK,
        ConfigurationEntryService.DISPLAY_STYLE_LIGHT,
    )

    VALID_DISPLAY_TYPES = (
        ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
        ConfigurationEntryService.DISPLAY_TYPE_STANDARD,
        ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
        ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
        ConfigurationEntryService.DISPLAY_TYPE_LINKS_ONLY,
        ConfigurationEntryService.DISPLAY_TYPE_ACCORDION,
        ConfigurationEntryService.DISPLAY_TYPE_COMPACT,
    )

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

    def _resolve_config(self, user_id: Optional[int] = None) -> UserConfig:
        if user_id is None:
            return self.get_default_config()
        config = self.get_config(user_id)
        if config is None:
            raise ValueError(f"UserConfig not found for user_id={user_id}")
        return config

    def to_dict(self, user_id: Optional[int] = None) -> Dict[str, Any]:
        """Serialize UserConfig columns into a dictionary."""
        config = self._resolve_config(user_id=user_id)
        return {
            col.name: getattr(config, col.name)
            for col in UserConfig.__table__.columns
        }

    def update(
        self, json_data: Dict[str, Any], user_id: Optional[int] = None
    ) -> UserConfig:
        """Update fields on UserConfig with automatic column-type coercion."""
        config = self._resolve_config(user_id=user_id)
        columns = UserConfig.__table__.columns
        for key, value in json_data.items():
            if key in columns:
                try:
                    setattr(config, key, _coerce_column_value(columns[key], value))
                except (ValueError, TypeError):
                    continue
            else:
                logger.warning("UserConfig has no attribute '%s'", key)
        self._finish_write()
        return config

    def set_display_style(
        self, style: str, user_id: Optional[int] = None
    ) -> UserConfig:
        """Set and validate the active display style theme."""
        if style not in self.VALID_DISPLAY_STYLES:
            raise ValueError(f"Invalid display style: '{style}'")
        return self.update({"display_style": style}, user_id=user_id)

    def set_display_type(
        self, display_type: str, user_id: Optional[int] = None
    ) -> UserConfig:
        """Set and validate the active card layout type."""
        if display_type not in self.VALID_DISPLAY_TYPES:
            raise ValueError(f"Invalid display type: '{display_type}'")
        return self.update({"display_type": display_type}, user_id=user_id)

    def apply_preset(
        self, preset_name: str, user_id: Optional[int] = None
    ) -> UserConfig:
        """Apply a predefined UI display preset ('search-engine', 'gallery', or 'news')."""
        preset_key = preset_name.lower().replace(" ", "-").replace("_", "-")
        if preset_key in ("search-engine", "search"):
            return self.update(
                {
                    "display_type": ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE,
                    "show_icons": False,
                    "thumbnails_as_icons": False,
                    "small_icons": True,
                    "click_behavior_modal_window": False,
                },
                user_id=user_id,
            )
        if preset_key == "gallery":
            return self.update(
                {
                    "display_type": ConfigurationEntryService.DISPLAY_TYPE_GALLERY,
                    "show_icons": True,
                    "thumbnails_as_icons": True,
                    "small_icons": False,
                    "click_behavior_modal_window": True,
                },
                user_id=user_id,
            )
        if preset_key in ("news", "content-centric"):
            return self.update(
                {
                    "display_type": ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC,
                    "show_icons": True,
                    "thumbnails_as_icons": True,
                    "small_icons": True,
                    "click_behavior_modal_window": False,
                },
                user_id=user_id,
            )
        raise ValueError(f"Unknown preset name: '{preset_name}'")

    def reset_defaults(
        self,
        defaults: Optional[Dict[str, Any]] = None,
        user_id: Optional[int] = None,
    ) -> UserConfig:
        """Reset UserConfig display and pagination options to defaults."""
        target_defaults = defaults if defaults is not None else self.USER_CONFIG_DEFAULTS
        return self.update(target_defaults, user_id=user_id)

    def get_display_style(self, user_id: Optional[int] = None) -> str:
        """Return the active display theme style."""
        config = self._resolve_config(user_id=user_id)
        return config.display_style or ConfigurationEntryService.DISPLAY_STYLE_DARK

    def get_display_type(self, user_id: Optional[int] = None) -> str:
        """Return the active layout card type."""
        config = self._resolve_config(user_id=user_id)
        return config.display_type or ConfigurationEntryService.DISPLAY_TYPE_GALLERY

    def get_alphas(self, user_id: Optional[int] = None) -> Tuple[float, float]:
        """Return transparency alphas for visited and dead entries."""
        config = self._resolve_config(user_id=user_id)
        visit_alpha = float(
            config.entries_visit_alpha
            if config.entries_visit_alpha is not None
            else 0.6
        )
        dead_alpha = float(
            config.entries_dead_alpha
            if config.entries_dead_alpha is not None
            else 0.4
        )
        return visit_alpha, dead_alpha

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
