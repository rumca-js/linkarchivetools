"""
Converts Database to information about RSS feeds.
"""

import shutil
from datetime import datetime
import time
import argparse
from pathlib import Path
from sqlalchemy import create_engine

from webtoolkit import RemoteUrl, BaseUrl
from linkarchivetools import tableconfig

from .utils.reflected import (
    ReflectedEntryTable,
    ReflectedEntryCompactedTags,
    ReflectedSocialData,
    ReflectedTable,
)


def print_time_diff(start_time):
    elapsed_time_seconds = time.time() - start_time
    elapsed_minutes = int(elapsed_time_seconds // 60)
    elapsed_seconds = int(elapsed_time_seconds % 60)
    print(f"Time: {elapsed_minutes}:{elapsed_seconds}")


class Db2Feeds(object):
    """
    Converter DB -> feeds.
    """

    def __init__(
        self,
        input_db=None,
        output_db=None,
        verbose=True,
        clean=False,
        remote_server="",
        output_format=None,
        read_internet_links=False,
        update_feed=False,
    ):
        """
        Constructor
        @param read_internet_links Read links to find RSS feeds
        @param update_feed Many things are copied from original entry.
                          If this setting is true, feed entry fetches title, and other properties
        """
        self.input_db = input_db
        self.output_db = output_db
        self.verbose = verbose
        self.clean = clean
        self.remote_server = remote_server
        self.output_format = output_format
        self.read_internet_links = read_internet_links
        self.update_feed = update_feed

        self.new_table = None

        if self.output_db:
            self.output_format = "SQLITE"
        self.make_output_db()

    def make_output_db(self):
        if self.output_format != "SQLITE":
            self.new_engine = None
            self.new_connection = None
            return

        new_path = Path(self.output_db)
        if new_path.exists() and self.clean:
            new_path.unlink()

        if not new_path.exists():
            shutil.copy(self.input_db, self.output_db)
            self.new_engine = create_engine(f"sqlite:///{self.output_db}")
            with self.new_engine.connect() as new_connection:
                self.new_connection = new_connection
                self.truncate_tables()

        self.new_engine = create_engine(f"sqlite:///{self.output_db}")

    def convert(self):
        """
        API
        """
        self.engine = create_engine(f"sqlite:///{self.input_db}")
        with self.engine.connect() as connection:
            self.connection = connection
            if self.new_engine:
                with self.new_engine.connect() as new_connection:
                    self.new_connection = new_connection
                    self.convert_entries()
            else:
                self.convert_entries()

    def convert_entries(self):
        if self.clean:
            self.truncate_tables()

        self.new_table = None
        if self.new_engine:
            self.new_table = ReflectedEntryTable(self.new_engine, self.new_connection)

        table = ReflectedEntryTable(self.engine, self.connection)
        for entry in table.get_entries_good():
            self.convert_entry(entry)

    def convert_entry(self, entry):
        url = BaseUrl(entry.link)
        feeds = url.get_feeds()

        if len(feeds) == 0:
            if self.read_internet_links:
                if self.remote_server:
                    url_ex = RemoteUrl(
                        remote_server_location=self.remote_server, url=entry.link
                    )
                    url_ex.get_response()
                    feeds.extend(url_ex.get_feeds())

        for feed in feeds:
            data = self.prepare_data(entry, feed)

            if self.new_table:
                if not self.new_table.exists(link=feed):
                    self.print_data(entry, data)
                    self.copy_entry(entry, self.new_table, data)
            else:
                self.print_data(entry, data)

    def prepare_data(self, entry, feed):
        data = {}
        data["link"] = feed
        data["title"] = entry.title
        data["page_rating_votes"] = entry.page_rating_votes
        data["manual_status_code"] = entry.manual_status_code
        data["thumbnail"] = entry.thumbnail
        data["language"] = entry.language

        data["date_created"] = datetime.now()
        data["date_published"] = entry.date_published

        # not null requirement
        data["source_url"] = ""
        data["permanent"] = False
        data["bookmarked"] = False
        data["status_code"] = entry.status_code
        data["contents_type"] = 0
        data["page_rating_contents"] = 0
        data["page_rating_visits"] = 0
        data["page_rating"] = 0

        if self.update_feed and self.remote_server:
            url_feed = RemoteUrl(remote_server=self.remote_server, url=feed)
            url_feed.get_response()

            data["title"] = url_feed.get_title()
            data["description"] = url_feed.get_description()
            data["status_code"] = url_feed.get_status_code()
            data["thumbnail"] = url_feed.get_thumbnail()
            data["date_published"] = url_feed.get_date_published()
        return data

    def copy_entry(self, entry, entry_table, data):
        """ """
        new_entry_id = entry_table.insert_json(data)
        self.copy_tags(entry, new_entry_id)
        self.copy_social_data(entry, new_entry_id)

    def copy_tags(self, entry, new_entry_id):
        source_entry_compacted_tags = ReflectedEntryCompactedTags(
            self.engine, self.connection
        )
        tags = source_entry_compacted_tags.get_tags(entry.id)

        entry_tag_data = {}
        for tag in tags:
            entry_tag_data["tag"] = tag
            entry_tag_data["entry_id"] = new_entry_id
            destination_entry_compacted_tags = ReflectedEntryCompactedTags(
                self.new_engine, self.new_connection
            )
            destination_entry_compacted_tags.insert_json_data(entry_tag_data)

    def copy_social_data(self, entry, new_entry_id):
        source_entry_social_data = ReflectedSocialData(self.engine, self.connection)
        social_data = source_entry_social_data.get_json(entry.id)
        if social_data:
            if "id" in social_data:
                del social_data["id"]
            social_data["entry_id"] = new_entry_id

            destination_entry_social_data = ReflectedSocialData(
                self.new_engine, self.new_connection
            )
            destination_entry_social_data.insert_json_data(social_data)

    def truncate_tables(self):
        if not self.new_engine:
            return

        table_names = self.get_table_names()
        for table_name in table_names:
            table = ReflectedTable(self.new_engine, self.new_connection)
            table.truncate_table(table_name)

        table = ReflectedTable(self.new_engine, self.new_connection)
        table.vacuum()

    def get_table_names(self):
        return tableconfig.get_backup_tables()

    def print_data(self, entry, data):
        """
        If we print to SQLITE we want to see progress so we display it anyway
        """
        if not self.verbose:
            return

        link = data["link"]
        title = data["title"]
        page_rating_votes = data["page_rating_votes"]

        if self.output_format == "LINES" or self.output_format == "SQLITE":
            print(f"[{page_rating_votes}] {link} - {title}")
            user_tags = ReflectedEntryCompactedTags(self.engine, self.connection)
            tags = user_tags.get_tags_string(entry.id)
            if tags:
                print(f"{tags}")
        elif self.output_format == "JSON":
            user_tags = ReflectedEntryCompactedTags(self.engine, self.connection)
            tags = user_tags.get_tags(entry.id)
            print(
                f"""
            \{ "title" : "{title}",
              "link" : "{link}",
              "page_rating_votes : {page_rating_votes},
              "tags" : {tags}
            \}"""
            )
        else:
            print("Unsupported output format")


class Db2FeedsParser(object):
    def parse(self):
        parser = argparse.ArgumentParser( description="Database links to feeds converter program" )
        parser.add_argument("--db", default="catalog.db", help="DB to be scanned")
        parser.add_argument("--output-db", help="File to be created")
        parser.add_argument( "--update-rss", action="store_true", help="Reads RSS to check it's title and properties", )
        parser.add_argument( "--clean", action="store_true", help="If output db exists, then it is removed at start", )
        parser.add_argument( "--read-internet-links", action="store_true", help="Reads entries to check if contains RSS. Without it only calculated RSS are returned", )
        parser.add_argument( "--output-format", default="LINES", help="format of display. LINES, JSON, SQLITE", )
        parser.add_argument( "--crawling-server", default="", help="Remote crawling server" )

        args = parser.parse_args()

        return parser, args


def main():
    parser = Db2FeedsParser()
    parser, args = parser.parse()

    path = Path(args.db)
    if not path.exists():
        print("File {} does not exist".format(path))
        return

    start_time = time.time()

    reader = Db2Feeds(
        input_db=args.db,
        output_db=args.output_db,
        clean=args.clean,
        remote_server=args.crawling_server,
        output_format=args.output_format,
    )
    reader.convert()

    print_time_diff(start_time)


if __name__ == "__main__":
    main()
