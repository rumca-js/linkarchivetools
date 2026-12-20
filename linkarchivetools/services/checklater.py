from sqlalchemy import select

from ..model.definitions import LinkDataModel, ReadLater
from .ormservice import OrmService


class CheckLaterService(OrmService):
    model_class = ReadLater

    def get(self, entry_id):
        return self.session.scalar(
            select(ReadLater).where(ReadLater.entry_id == entry_id).limit(1)
        )

    def get_all_entry_ids(self):
        return list(self.session.scalars(select(ReadLater.entry_id)))

    def is_checked(self, entry):
        return self.get(entry.id) is not None

    def check_later(self, entry):
        if self.is_checked(entry):
            return None

        read_later = ReadLater(entry_id=entry.id, user_id=None)
        self.session.add(read_later)
        self._finish_write()
        return read_later.id is not None

    def not_check_later(self, entry):
        row = self.get(entry.id)
        if row:
            self.session.delete(row)
            self._finish_write()
            return True
        return False

    def get_entries(self):
        result = []
        for entry_id in self.get_all_entry_ids():
            result.append(self.session.get(LinkDataModel, entry_id))
        return result
