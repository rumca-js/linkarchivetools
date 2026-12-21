import os
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import select

from ..model.definitions import ConfigurationEntry
from .ormservice import OrmService


class ConfigurationEntryService(OrmService):
    model_class = ConfigurationEntry

    DISPLAY_STYLE_LIGHT = "style-light"
    DISPLAY_STYLE_DARK = "style-dark"

    ACCESS_TYPE_ALL = "access-type-all"
    ACCESS_TYPE_LOGGED = "access-type-logged"
    ACCESS_TYPE_OWNER = "access-type-owner"
    ACCESS_TYPE_STAFF = "access-type-staff"

    DISPLAY_TYPE_STANDARD = "standard"
    DISPLAY_TYPE_GALLERY = "gallery"
    DISPLAY_TYPE_SEARCH_ENGINE = "search-engine"
    DISPLAY_TYPE_CONTENT_CENTRIC = "content-centric"
    DISPLAY_TYPE_ACCORDION = "accordion"
    DISPLAY_TYPE_LINKS_ONLY = "links-only"
    DISPLAY_TYPE_COMPACT = "compact"

    CONFIGURATION_NEWS = "News"
    CONFIGURATION_GALLERY = "Gallery"
    CONFIGURATION_SEARCH_ENGINE = "Search Engine"

    FEATURE_FLAG_KEYS = (
        "enable_background_jobs",
        "enable_social_data",
        "enable_crawling",
        "enable_keyword_support",
        "enable_domain_support",
        "enable_file_support",
        "enable_link_archiving",
        "enable_source_archiving",
    )

    def get(self, id=None):
        """Return the row for ``id`` or the singleton configuration entry, creating it if absent."""
        if id is not None:
            return super().get(id)

        row = self.session.scalar(select(ConfigurationEntry).limit(1))
        if row is not None:
            return row

        instance = ConfigurationEntry()
        self.session.add(instance)
        self._finish_write()
        self.session.refresh(instance)
        return instance

    def update(self, json_data):
        """Update fields on the singleton configuration entry."""
        config_entry = self.get()
        for key, value in json_data.items():
            setattr(config_entry, key, value)
        self._finish_write()
        return config_entry

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the singleton configuration entry columns into a dictionary."""
        config = self.get()
        return {
            col.name: getattr(config, col.name)
            for col in ConfigurationEntry.__table__.columns
        }

    def apply_preset(self, preset_name: str) -> ConfigurationEntry:
        """Apply a predefined UI display preset ('search-engine', 'gallery', or 'news')."""
        preset_key = preset_name.lower().replace(" ", "-").replace("_", "-")
        if preset_key in ("search-engine", "search"):
            return self.update(
                {
                    "display_type": self.DISPLAY_TYPE_SEARCH_ENGINE,
                    "show_icons": False,
                    "thumbnails_as_icons": False,
                    "small_icons": True,
                    "click_behavior_modal_window": False,
                }
            )
        if preset_key == "gallery":
            return self.update(
                {
                    "display_type": self.DISPLAY_TYPE_GALLERY,
                    "show_icons": True,
                    "thumbnails_as_icons": True,
                    "small_icons": False,
                    "click_behavior_modal_window": True,
                }
            )
        if preset_key in ("news", "content-centric"):
            return self.update(
                {
                    "display_type": self.DISPLAY_TYPE_CONTENT_CENTRIC,
                    "show_icons": True,
                    "thumbnails_as_icons": True,
                    "small_icons": True,
                    "click_behavior_modal_window": False,
                }
            )
        raise ValueError(f"Unknown preset name: '{preset_name}'")

    def get_display_style(self) -> str:
        """Return the active display theme style."""
        return self.get().display_style or self.DISPLAY_STYLE_DARK

    def get_display_type(self) -> str:
        """Return the active layout card type."""
        return self.get().display_type or self.DISPLAY_TYPE_GALLERY

    def get_alphas(self) -> Tuple[float, float]:
        """Return transparency alphas for visited and dead entries."""
        config = self.get()
        visit_alpha = float(
            config.entries_visit_alpha
            if config.entries_visit_alpha is not None
            else 0.6
        )
        dead_alpha = float(
            config.entries_dead_alpha if config.entries_dead_alpha is not None else 0.4
        )
        return visit_alpha, dead_alpha

    def get_feature_flags(self) -> Dict[str, bool]:
        """Return all supported enable_* feature flags and their boolean states."""
        config = self.get()
        return {
            key: bool(getattr(config, key, False)) for key in self.FEATURE_FLAG_KEYS
        }

    def set_feature_flag(
        self, feature_name: str, enabled: Optional[bool] = None
    ) -> Tuple[str, bool]:
        """Set or toggle an enable_* feature flag, returning (canonical_name, new_state)."""
        canonical = feature_name.lower().replace("-", "_")
        if not canonical.startswith("enable_"):
            canonical = f"enable_{canonical}"

        if canonical not in self.FEATURE_FLAG_KEYS:
            raise ValueError(f"Unknown feature flag: '{feature_name}'")

        config = self.get()
        if enabled is None:
            target_val = not bool(getattr(config, canonical, False))
        else:
            target_val = bool(enabled)

        self.update({canonical: target_val})
        return canonical, target_val

    def _resolve_data_dir(
        self,
        attr_name: str,
        env_keys: Tuple[str, ...],
        default: Optional[str] = None,
    ) -> Optional[Path]:
        config = self.get()
        db_val = (getattr(config, attr_name, None) or "").strip()
        if db_val:
            return Path(db_val).expanduser().resolve()

        for env_key in env_keys:
            env_val = (os.environ.get(env_key) or "").strip()
            if env_val:
                return Path(env_val).expanduser().resolve()

        if default is not None and str(default).strip():
            return Path(default).expanduser().resolve()
        return None

    def get_import_dir(self, default: Optional[str] = None) -> Optional[Path]:
        """Resolve import directory from DB ``data_import_path``, env vars, or ``default``."""
        return self._resolve_data_dir(
            "data_import_path",
            ("IMPORT_DIR"),
            default=default,
        )

    def get_export_dir(self, default: Optional[str] = None) -> Optional[Path]:
        """Resolve export directory from DB ``data_export_path``, env vars, or ``default``."""
        return self._resolve_data_dir(
            "data_export_path",
            ("EXPORT_DIR"),
            default=default,
        )


# Module-level definitions for DISPLAY_STYLE, ACCESS_TYPE, DISPLAY_TYPE, and CONFIGURATION presets
DISPLAY_STYLE_LIGHT = ConfigurationEntryService.DISPLAY_STYLE_LIGHT
DISPLAY_STYLE_DARK = ConfigurationEntryService.DISPLAY_STYLE_DARK

ACCESS_TYPE_ALL = ConfigurationEntryService.ACCESS_TYPE_ALL
ACCESS_TYPE_LOGGED = ConfigurationEntryService.ACCESS_TYPE_LOGGED
ACCESS_TYPE_OWNER = ConfigurationEntryService.ACCESS_TYPE_OWNER
ACCESS_TYPE_STAFF = ConfigurationEntryService.ACCESS_TYPE_STAFF

DISPLAY_TYPE_STANDARD = ConfigurationEntryService.DISPLAY_TYPE_STANDARD
DISPLAY_TYPE_GALLERY = ConfigurationEntryService.DISPLAY_TYPE_GALLERY
DISPLAY_TYPE_SEARCH_ENGINE = ConfigurationEntryService.DISPLAY_TYPE_SEARCH_ENGINE
DISPLAY_TYPE_CONTENT_CENTRIC = ConfigurationEntryService.DISPLAY_TYPE_CONTENT_CENTRIC
DISPLAY_TYPE_ACCORDION = ConfigurationEntryService.DISPLAY_TYPE_ACCORDION
DISPLAY_TYPE_LINKS_ONLY = ConfigurationEntryService.DISPLAY_TYPE_LINKS_ONLY
DISPLAY_TYPE_COMPACT = ConfigurationEntryService.DISPLAY_TYPE_COMPACT

CONFIGURATION_NEWS = ConfigurationEntryService.CONFIGURATION_NEWS
CONFIGURATION_GALLERY = ConfigurationEntryService.CONFIGURATION_GALLERY
CONFIGURATION_SEARCH_ENGINE = ConfigurationEntryService.CONFIGURATION_SEARCH_ENGINE
