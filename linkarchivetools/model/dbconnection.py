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
        for table_name in table_names:
            table = BaseTable(connection=self, table_name=table_name)
            reflected_table = table.get_reflected_table(table_name)
            if reflected_table.is_valid():
                reflected_table.truncate()

        table = ReflectedTable(engine=self.engine, connection=self.connection)
        table.vacuum()

    def get_table(self, table_name):
        return ReflectedGenericTable(engine=self.engine, connection=self.connection, table_name=table_name)

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None
