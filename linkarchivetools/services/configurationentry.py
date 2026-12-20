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

