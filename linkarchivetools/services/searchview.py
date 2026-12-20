"""SearchView service for managing saved search views and filter presets."""

from typing import Any, Dict, List, Optional

from sqlalchemy import select, update

from ..model.definitions import SearchView
from .ormservice import OrmService


class SearchViewService(OrmService):
    """Domain and persistence service for ``SearchView`` records."""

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

    def list_views(
        self,
        order_by: str = "priority",
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[SearchView]:
        """List configured search views ordered by priority, name, or id."""
        stmt = select(SearchView)
        if order_by == "name":
            stmt = stmt.order_by(SearchView.name.asc())
        elif order_by == "id":
            stmt = stmt.order_by(SearchView.id.asc())
        else:
            stmt = stmt.order_by(
                SearchView.default.desc(),
                SearchView.priority.asc(),
                SearchView.id.asc(),
            )

        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        return list(self.session.scalars(stmt).all())

    def get_view(self, view_id: int) -> Optional[SearchView]:
        """Retrieve a search view by primary key ID."""
        return super().get(view_id)

    def get_by_name(self, name: str) -> Optional[SearchView]:
        """Retrieve a search view by exact name."""
        stmt = select(SearchView).where(SearchView.name == name)
        return self.session.scalar(stmt)

    def create_view(self, data: Dict[str, Any]) -> SearchView:
        """Validate and create a new search view."""
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("Name is required and cannot be empty.")
        if len(name) > 500:
            raise ValueError("Name cannot exceed 500 characters.")

        if self.get_by_name(name):
            raise ValueError(f"A search view with name '{name}' already exists.")

        default = self._parse_bool(data.get("default", False))
        try:
            priority = int(data.get("priority", 0) or 0)
        except (ValueError, TypeError):
            priority = 0

        if default:
            self._clear_defaults()

        view = SearchView(
            name=name,
            default=default,
            priority=priority,
            filter_statement=str(data.get("filter_statement", "") or "").strip(),
            order_by=str(data.get("order_by", "") or "").strip(),
            hover_text=data.get("hover_text") or "",
            icon=data.get("icon") or "",
            entry_limit=data.get("entry_limit", 0),
            auto_fetch=bool(data.get("auto_fetch", False)),
            date_published_day_limit=data.get("date_published_day_limit", 0),
            date_created_day_limit=data.get("date_created_day_limit", 0),
            user=bool(data.get("user", False)),
        )
        self.session.add(view)
        self._finish_write()
        return view

    def update_view(self, view_id: int, data: Dict[str, Any]) -> SearchView:
        """Validate and update an existing search view."""
        view = self.get_view(view_id)
        if not view:
            raise ValueError(f"Search view with ID {view_id} not found.")

        if "name" in data:
            name = str(data["name"]).strip()
            if not name:
                raise ValueError("Name cannot be empty.")
            if len(name) > 500:
                raise ValueError("Name cannot exceed 500 characters.")
            existing = self.get_by_name(name)
            if existing and existing.id != view_id:
                raise ValueError(f"A search view with name '{name}' already exists.")
            view.name = name

        if "default" in data:
            is_default = self._parse_bool(data["default"])
            if is_default:
                self._clear_defaults(exclude_id=view_id)
            view.default = is_default

        if "priority" in data:
            try:
                view.priority = int(data["priority"] or 0)
            except (ValueError, TypeError):
                view.priority = 0

        if "filter_statement" in data:
            view.filter_statement = str(data["filter_statement"] or "").strip()

        if "order_by" in data:
            view.order_by = str(data["order_by"] or "").strip()

        for optional_field in (
            "hover_text",
            "icon",
            "entry_limit",
            "auto_fetch",
            "date_published_day_limit",
            "date_created_day_limit",
            "user",
        ):
            if optional_field in data:
                setattr(view, optional_field, data[optional_field])

        self._finish_write()
        return view

    def delete_view(self, view_id: int) -> bool:
        """Delete a search view by ID; raise ValueError if missing."""
        view = self.get_view(view_id)
        if not view:
            raise ValueError(f"Search view with ID {view_id} not found.")

        self.session.delete(view)
        self._finish_write()
        return True

    def set_default(self, view_id: int) -> SearchView:
        """Mark ``view_id`` as default and clear ``default`` on all other views."""
        view = self.get_view(view_id)
        if not view:
            raise ValueError(f"Search view with ID {view_id} not found.")

        self._clear_defaults(exclude_id=view_id)
        view.default = True
        self._finish_write()
        return view

    def ensure_single_default(self) -> None:
        """Ensure at most one SearchView has ``default=True``."""
        stmt = (
            select(SearchView)
            .where(SearchView.default == True)
            .order_by(SearchView.priority.asc(), SearchView.id.asc())
        )
        defaults = list(self.session.scalars(stmt).all())
        if len(defaults) > 1:
            self._clear_defaults(exclude_id=defaults[0].id)
            self._finish_write()

    def _clear_defaults(self, exclude_id: Optional[int] = None) -> None:
        stmt = update(SearchView).values(default=False)
        if exclude_id is not None:
            stmt = stmt.where(SearchView.id != exclude_id)
        self.session.execute(stmt)

    @staticmethod
    def to_dict(view: SearchView) -> Dict[str, Any]:
        """Serialize a SearchView to a JSON-compatible dictionary."""
        return {
            "id": view.id,
            "name": view.name,
            "default": bool(view.default),
            "priority": view.priority,
            "filter_statement": view.filter_statement or "",
            "order_by": view.order_by or "",
        }

    @staticmethod
    def _parse_bool(val: Any) -> bool:
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return val != 0
        if isinstance(val, str):
            return val.lower() in ("true", "1", "yes", "on", "t")
        return False
