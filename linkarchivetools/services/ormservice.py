"""Base class for business services backed by declared ORM models.

Pass a caller-owned SQLAlchemy Session for normal use. In that mode services
flush changes when an id is needed, but leave commit and rollback to the caller.
For example::

    with Session(engine) as session:
        jobs = BackgroundJobService(session=session)
        job_id = jobs.create_single_job("refresh", subject="all")
        session.commit()

The ``connection=`` argument is retained as a migration bridge for the legacy
DbConnection API; sessions created through that path are owned by this service
and write operations commit immediately to match the previous behavior.
"""

from typing import Any
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session


def coerce_column_value(column: Any, value: Any) -> Any:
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


class OrmService:
    model_class = None

    def __init__(self, session: Session | None = None, *, connection=None):
        # Permit the old positional ``Service(db_connection)`` form as well as
        # the explicit ``connection=`` keyword during the migration.
        if (
            session is not None
            and not isinstance(session, Session)
            and hasattr(session, "engine")
            and hasattr(session, "connection")
        ):
            connection = session
            session = None
        if self.model_class is None:
            raise TypeError("OrmService subclasses must define model_class")
        if session is not None and connection is not None:
            raise ValueError("Pass either session or connection, not both")
        if session is None and connection is None:
            raise ValueError("A SQLAlchemy session is required")

        self.connection = connection  # compatibility for older service callers
        self._owns_session = session is None
        self.session = (
            session
            if session is not None
            else Session(bind=connection.connection, expire_on_commit=False)
        )

    def _finish_write(self):
        self.session.flush()
        if self._owns_session:
            self.session.commit()

    def get(self, id):
        return self.session.get(self.model_class, id)

    def count(self):
        return self.session.scalar(select(func.count()).select_from(self.model_class))

    def truncate(self):
        self.session.execute(delete(self.model_class))
        self._finish_write()

    def insert_json_data(self, json_data):
        """Compatibility helper; new callers may add mapped instances directly."""
        instance = self.model_class(**json_data)
        self.session.add(instance)
        self._finish_write()
        return instance.id

    def close(self):
        """Close only sessions created by the legacy ``connection=`` path."""
        if self._owns_session:
            self.session.close()
