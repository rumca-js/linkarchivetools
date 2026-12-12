import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine

from linkarchivetools import (
   Db2JSON,
)
from linkarchivetools.utils.reflected import (
    ReflectedEntryTable,
    ReflectedSocialData,
    ReflectedUserTags,
)

from .dbtestcase import DbTestCase


class Db2JSONTest(DbTestCase):
    def tearDown(self):
        out_dir = Path("test_json_out")
        if out_dir.exists():
            shutil.rmtree(out_dir)

    def test_constructor(self):
        self.create_db("input.db")
        self.clean_out()

        converter = Db2JSON(input_db="input.db", output_dir=".")

    def test_convert(self):
        self.create_db("input.db")
        self.clean_out()

        dt_created = datetime(2025, 1, 2, 3, 4, 5, 123000, tzinfo=timezone.utc)
        dt_published = datetime(2025, 2, 3, 4, 5, 6, 456000, tzinfo=timezone.utc)
        dt_dead = datetime(2025, 3, 4, 5, 6, 7, 789000, tzinfo=timezone.utc)
        dt_updated = datetime(2025, 4, 5, 6, 7, 8, 111000, tzinfo=timezone.utc)
        dt_modified = datetime(2025, 5, 6, 7, 8, 9, 222000, tzinfo=timezone.utc)

        engine = create_engine("sqlite:///input.db")
        with engine.connect() as connection:
            entry_table = ReflectedEntryTable(engine=engine, connection=connection)
            first_id = entry_table.insert_json({
                "link": "https://youtube.com/channel/12345678",
                "title": "Test title",
                "description": "Test description",
                "date_created": dt_created,
                "date_published": dt_published,
                "date_dead_since": dt_dead,
                "date_update_last": dt_updated,
                "date_last_modified": dt_modified,
                "bookmarked": True,
                "permanent": True,
                "author": "Test author",
                "album": "Test album",
                "language": "en",
                "page_rating_contents": 10,
                "page_rating_votes": 80,
                "page_rating_visits": 5,
                "page_rating": 42,
                "age": 18,
                "status_code": 200,
                "manual_status_code": 404,
                "thumbnail": "https://example.com/thumb.jpg",
                "source_url": "https://youtube.com/feeds/videos.xml?channel_id=12345678",
            })

            social_table = ReflectedSocialData(engine=engine, connection=connection)
            social_table.insert_json_data({
                "entry_id": first_id,
                "thumbs_up": 100,
                "thumbs_down": 2,
                "view_count": 1000,
                "rating": 5,
                "upvote_ratio": 98,
                "upvote_diff": 98,
                "upvote_view_ratio": 10,
                "stars": 123,
                "followers_count": 456,
                "date_updated": dt_updated,
            })

            tags_table = ReflectedUserTags(engine=engine, connection=connection)
            tags_table.insert_json_data({"entry_id": first_id, "tag": "video", "user_id": 1, "date": dt_created})
            tags_table.insert_json_data({"entry_id": first_id, "tag": "tech", "user_id": 1, "date": dt_created})

            second_id = entry_table.insert_json(self.get_default_entry_data(url="https://google.com"))

        out_dir = Path("test_json_out")
        converter = Db2JSON(input_db="input.db", output_dir=str(out_dir), format="entries")
        converter.convert()

        out_file = out_dir / "entries_0.json"
        self.assertTrue(out_file.exists())

        rows = json.loads(out_file.read_text())
        self.assertEqual(len(rows), 2)

        first = rows[0]
        self.assertEqual(first["id"], first_id)
        self.assertEqual(first["link"], "https://youtube.com/channel/12345678")
        self.assertEqual(first["title"], "Test title")
        self.assertEqual(first["description"], "Test description")
        self.assertEqual(first["date_created"], "2025-01-02T03:04:05.123")
        self.assertEqual(first["date_published"], "2025-02-03T04:05:06.456")
        self.assertEqual(first["date_dead_since"], "2025-03-04T05:06:07.789")
        self.assertEqual(first["date_update_last"], "2025-04-05T06:07:08.111")
        self.assertEqual(first["date_last_modified"], "2025-05-06T07:08:09.222")
        self.assertIs(first["bookmarked"], True)
        self.assertIs(first["permanent"], True)
        self.assertEqual(first["author"], "Test author")
        self.assertEqual(first["album"], "Test album")
        self.assertEqual(first["language"], "en")
        self.assertEqual(first["page_rating_contents"], 10)
        self.assertEqual(first["page_rating_votes"], 80)
        self.assertEqual(first["page_rating_visits"], 5)
        self.assertEqual(first["page_rating"], 42)
        self.assertEqual(first["age"], 18)
        self.assertEqual(first["status_code"], 200)
        self.assertEqual(first["manual_status_code"], 404)
        self.assertEqual(first["thumbnail"], "https://example.com/thumb.jpg")
        self.assertEqual(first["source_url"], "https://youtube.com/feeds/videos.xml?channel_id=12345678")
        self.assertEqual(first["source_title"], "")
        self.assertIsNone(first["backgroundcolor"])
        self.assertEqual(first["alpha"], 1.0)
        self.assertEqual(first["thumbs_up"], 100)
        self.assertEqual(first["thumbs_down"], 2)
        self.assertEqual(first["view_count"], 1000)
        self.assertEqual(first["rating"], 5)
        self.assertEqual(first["upvote_ratio"], 98)
        self.assertEqual(first["upvote_diff"], 98)
        self.assertEqual(first["upvote_view_ratio"], 10)
        self.assertEqual(first["stars"], 123)
        self.assertEqual(first["followers_count"], 456)
        self.assertEqual(first["tags"], ["video", "tech"])

        second = rows[1]
        self.assertEqual(second["id"], second_id)
        self.assertEqual(second["link"], "https://google.com")
        self.assertIsNone(second["date_created"])
        self.assertIsNone(second["date_published"])
        self.assertIsNone(second["date_dead_since"])
        self.assertIsNone(second["date_update_last"])
        self.assertIsNone(second["date_last_modified"])
        self.assertEqual(second["manual_status_code"], 0)
        self.assertEqual(second["tags"], [])
        self.assertNotIn("thumbs_up", second)
        self.assertNotIn("rating", second)
