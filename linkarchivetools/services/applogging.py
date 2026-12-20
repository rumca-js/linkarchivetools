"""
TODO remove hardcoded values
"""

import traceback
from datetime import datetime
from sqlalchemy import select

from .ormservice import OrmService
from ..model.definitions import AppLogging


class AppLoggingService(OrmService):
    model_class = AppLogging

    DEBUG = 10
    INFO = 20
    WARNING = 30
    ERROR = 40
    CRITICAL = 50
    NOTIFICATION = 60

    def create_entry(self, info_text, detail_text="", level=INFO, stack=False):
        if len(info_text) > 1900:
            info_text = info_text[:1900]
        if len(detail_text) > 2900:
            detail_text = detail_text[:2900]

        entry = AppLogging(
            info_text=info_text,
            detail_text=detail_text,
            level=level,
            date=datetime.now(),
        )
        self.session.add(entry)
        self._finish_write()

        self.cleanup_overflow()

    def cleanup_overflow(self):
        """
        Cleans up
        """
        count_elements = self.count()

        if count_elements > self.get_max_log_entries():
            diff = count_elements - self.get_max_log_entries()

            oldest_entries = self.session.scalars(
                select(AppLogging)
                .order_by(AppLogging.date.asc(), AppLogging.id.asc())
                .limit(diff)
            )
            for entry in oldest_entries:
                self.session.delete(entry)
            self._finish_write()

    @staticmethod
    def get_max_log_entries():
        return 2000

    def debug(self, info_text, detail_text="", stack=False):
        print(info_text)

    def info(self, info_text, detail_text="", stack=False):
        self.create_entry(
            info_text, detail_text=detail_text, level=self.INFO, stack=stack
        )

    def warning(self, info_text, detail_text="", stack=False):
        self.create_entry(
            info_text, detail_text=detail_text, level=self.WARNING, stack=stack
        )

    def error(self, info_text, detail_text="", stack=False):
        print("Error: " + info_text)
        self.create_entry(
            info_text, detail_text=detail_text, level=self.ERROR, stack=stack
        )

    def notify(self, info_text, detail_text="", stack=False):
        self.create_entry(
            info_text, detail_text=detail_text, level=self.NOTIFICATION, stack=stack
        )

    def exc(self, exception_object, info_text="", detail_text="", stack=False):

        error_text = traceback.format_exc()
        print("Exception format")
        print(error_text)

        stack_lines = traceback.format_stack()
        stack_string = "".join(stack_lines)
        print("Stack:")
        print(stack_string)

        if not info_text:
            info_text = ""

        info_text = info_text + "\n" + str(exception_object)
        detail_text = error_text + "\n" + stack_string

        self.create_entry(
            info_text, detail_text=detail_text, level=self.ERROR, stack=stack
        )
