from sqlalchemy import select

from ..model.definitions import SearchView
from .ormservice import OrmService


class SearchViewService(OrmService):
    model_class = SearchView

    def get(self, id=None):
        if id is not None:
            return super().get(id)

        view = self.session.scalar(select(SearchView).limit(1))
        if view:
            return view

        view_id = self.add()
        return self.get(id=view_id)

    def add(self):
        view = SearchView(
            name="default",
            default=True,
            priority=0,
            filter_statement="",
            hover_text="",
            icon="",
            order_by="",
            entry_limit=0,
            auto_fetch=False,
            date_published_day_limit=0,
            date_created_day_limit=0,
            user=False,
        )
        self.session.add(view)
        self._finish_write()
        return view.id
