from ..model.definitions import LinkDataModel
from .ormservice import OrmService


class EntryVotes(OrmService):
    model_class = LinkDataModel

    def get(self, entry_id):
        entry = self.session.get(LinkDataModel, entry_id)
        if entry:
            return entry.page_rating_votes
        return None

    def set(self, entry_id, vote):
        entry = self.session.get(LinkDataModel, entry_id)
        if not entry:
            return None

        entry.page_rating_votes = vote
        self._finish_write()
        return entry.id
