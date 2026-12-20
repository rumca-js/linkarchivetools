from datetime import datetime
from sqlalchemy import select

from ..model.definitions import (
    ConfigurationEntry,
    EntryTransitionHistory,
    EntryVisitHistory,
    LinkDataModel,
)
from .ormservice import OrmService


class EntryTransitionHistoryService(OrmService):
    model_class = EntryTransitionHistory

    def get_transition(self, entry_from, entry_to):
        return self.session.scalar(
            select(EntryTransitionHistory)
            .where(
                EntryTransitionHistory.entry_from_id == entry_from.id,
                EntryTransitionHistory.entry_to_id == entry_to.id,
            )
            .limit(1)
        )

    def transition(self, entry_from, entry_to):
        transition = self.get_transition(entry_from, entry_to)
        if transition:
            transition.counter = (transition.counter or 0) + 1
            self._finish_write()
            return transition.id
        else:
            transition = EntryTransitionHistory(
                counter=1,
                entry_from_id=entry_from.id,
                entry_to_id=entry_to.id,
            )
            self.session.add(transition)
            self._finish_write()
            return transition.id


class EntryVisitHistoryService(OrmService):
    model_class = EntryVisitHistory

    def get_entry_visit(self, entry):
        return self.session.scalar(
            select(EntryVisitHistory)
            .where(EntryVisitHistory.entry_id == entry.id)
            .limit(1)
        )

    def get_last_visit(self):
        return self.session.scalar(
            select(EntryVisitHistory)
            .order_by(EntryVisitHistory.date_last_visit.desc())
            .limit(1)
        )

    def get_last_visit_entry(self):
        visit = self.get_last_visit()
        if visit:
            return self.session.get(LinkDataModel, visit.entry_id)

    def visited(self, entry):
        config_row = self.session.scalar(select(ConfigurationEntry).limit(1))
        if not config_row or not config_row.track_user_navigation:
            return

        visit = self.get_entry_visit(entry)
        last_visit = self.get_last_visit()  # has to be captured before we add visit
        last_entry = self.get_last_visit_entry()

        if not visit:
            visit = EntryVisitHistory(
                visits=1,
                date_last_visit=datetime.now(),  # TODO local time?
                entry_id=entry.id,
            )
            self.session.add(visit)
            self._finish_write()
            status = visit.id
        else:
            visit.visits = (visit.visits or 0) + 1
            visit.date_last_visit = datetime.now()  # TODO local time?
            self._finish_write()
            status = visit.id

        if last_visit:
            diff = datetime.now() - last_visit.date_last_visit
            if diff.total_seconds() > 3600:
                return status

        if last_entry and entry:
            if last_entry.id == entry.id:
                return status

            transitions = EntryTransitionHistoryService(session=self.session)
            transitions.transition(last_entry, entry)
            if self._owns_session:
                self.session.commit()

        return status
