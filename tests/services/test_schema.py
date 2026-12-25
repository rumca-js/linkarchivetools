from sqlalchemy import text

from linkarchivetools.services import SchemaService

from ..dbtestcase import DbTestCase


class SchemaServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_requires_engine(self):
        with self.assertRaises(ValueError):
            SchemaService.get_tables(engine=None)

    def test_get_tables_and_columns(self):
        engine = self.create_engine("input.db")
        # self.create_db("input.db")
        tables = SchemaService.get_tables(engine=engine)
        names = [t["name"] for t in tables]
        self.assertIn("linkdatamodel", names)
        self.assertIn("configurationentry", names)

        cols = SchemaService.get_table_columns("linkdatamodel", engine=engine)
        col_names = [c["name"] for c in cols]
        self.assertIn("link", col_names)
        self.assertIn("title", col_names)

        with self.assertRaises(ValueError):
            SchemaService.get_table_columns("nonexistent_table", engine=engine)

    def test_schema_diff_and_fix_table(self):
        engine = self.create_engine("input.db")

        diff = SchemaService.get_schema_diff("searchhistory", engine=engine)
        self.assertTrue(diff["defined_in_models"])
        self.assertTrue(diff["exists_in_db"])
        self.assertTrue(diff["is_synced"])

        with engine.begin() as conn:
            conn.execute(text('ALTER TABLE searchhistory ADD COLUMN extra_col TEXT'))

        diff_dirty = SchemaService.get_schema_diff("searchhistory", engine=engine)
        self.assertFalse(diff_dirty["is_synced"])
        self.assertEqual([c["name"] for c in diff_dirty["columns_to_remove"]], ["extra_col"])

        fix_res = SchemaService.fix_table_schema("searchhistory", engine=engine)
        self.assertTrue(fix_res["success"])
        self.assertEqual(fix_res["columns_removed"], ["extra_col"])

        diff_clean = SchemaService.get_schema_diff("searchhistory", engine=engine)
        self.assertTrue(diff_clean["is_synced"])

    def test_alter_column_default_and_backfill(self):
        engine = self.create_engine("input.db")
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO searchhistory (search_query) VALUES (NULL)")
            )

        res = SchemaService.alter_column_default(
            table_name="searchhistory",
            column_name="search_query",
            default_value="empty",
            backfill_existing=True,
            engine=engine,
        )
        self.assertTrue(res["success"])
        self.assertGreaterEqual(res["backfilled_count"], 1)

        with engine.connect() as conn:
            val = conn.execute(text("SELECT search_query FROM searchhistory")).scalar()
            self.assertEqual(val, "empty")
