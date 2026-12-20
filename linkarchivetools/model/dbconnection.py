import warnings

from sqlalchemy import create_engine
from sqlalchemy import (
    text,
)

from linkarchivetools.utils.reflected import (
   ReflectedTable,
   ReflectedGenericTable,
)
from linkarchivetools.tableconfig import get_tables


class DbConnection(object):
    """Deprecated. Use SQLAlchemy ``Engine`` and ``Session`` directly instead."""

    def __init__(self, db_file=None, engine=None, connection=None):
        warnings.warn(
            "DbConnection is deprecated; use SQLAlchemy Engine and Session directly instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        self.db_file = db_file

        if not engine:
            self.engine = DbConnection.create_engine(self.db_file)
        else:
            self.engine = engine

        if not connection:
            self.connection = self.engine.connect()
        else:
            self.connection = connection

        sql_text = f"PRAGMA journal_mode=WAL;"
        self.connection.execute(text(sql_text))
        self.connection.commit()

    def create_engine(db_file):
        engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
        return engine

    def truncate(self):
        from .basetable import BaseTable
        table_names = get_tables()

        reflected_table = ReflectedTable(engine=self.engine, connection=self.connection)

        for table in table_names:
            reflected_table.truncate_table(table)

        table = ReflectedTable(engine=self.engine, connection=self.connection)
        table.vacuum()

    def vacuum(self):
        table = ReflectedTable(engine=self.engine, connection=self.connection)
        table.vacuum()
        table.close()

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None
