"""
Converts database to JSON.
"""

import os
import sys
import json
import shutil
import time
from pathlib import Path
import argparse

from sqlalchemy import create_engine
from .model.serializers import entry_to_json
from .utils.reflected import (
    ReflectedSocialData,
    ReflectedUserTags,
    ReflectedEntryTable
)


def print_time_diff(start_time):
    elapsed_time_seconds = time.time() - start_time
    elapsed_minutes = int(elapsed_time_seconds // 60)
    elapsed_seconds = int(elapsed_time_seconds % 60)
    print(f"Time: {elapsed_minutes}:{elapsed_seconds}")


class Db2JSON(object):

    def __init__(self, input_db, output_dir, format=None, rows_max=1000):
        self.input_db = input_db
        self.output_dir = output_dir

        self.format = format
        self.rows_max = rows_max

        self.file_index = 0
        self.entry_index = 0
        self.handle = None

        self.rows = []

        self.processed = 0
        self.all = 0

        self.setup()

    def setup(self):
        path = Path(self.input_db)
        if not path.exists():
            print("File {} does not exist".format(path))
            return

        if self.output_dir and self.output_dir != ".":
            new_path = Path(self.output_dir)
            if new_path.exists():
                shutil.rmtree(new_path)
            new_path.mkdir()

        self.engine = create_engine(f"sqlite:///{self.input_db}")

    def write(self, entry):
        """Write entries to the specified directory, 1000 per file."""
        if self.handle == None:
            file_path = str(self.get_file_path())
            self.handle = open(file_path, "w")

        row = self.get_entry_json_data(entry)

        self.rows.append(row)

        self.entry_index += 1

        sys.stdout.write(f"{self.file_index}/{self.entry_index:04d}\r")

        if self.entry_index == self.rows_max:
            self.file_index += 1
            self.entry_index = 0
            self.finish_stream()

            file_path = str(self.get_file_path())
            self.handle = open(file_path, "w")

    def get_entry_json_data(self, entry):
        social_table = ReflectedSocialData(self.engine, self.connection)
        social_data = social_table.get(entry.id)

        tags_table = ReflectedUserTags(self.engine, self.connection)
        tags = tags_table.get_tags(entry.id)

        return entry_to_json(
            entry,
            with_id=True,
            social_data=social_data,
            tags=tags,
        )

    def get_file_path(self):
        filename = "{}_{}.json".format(self.format, str(self.file_index))
        if self.output_dir and self.output_dir != ".":
            return Path(self.output_dir) / filename
        else:
            return Path(filename)

    def close(self):
        if self.handle:
            self.finish_stream()
        self.handle = None

    def finish_stream(self):
        if not self.handle:
            return

        try:
            string = json.dumps(self.rows, indent=4)
            self.handle.write(string)
        except ValueError as e:
            print(f"Error writing file {file_path}: {e}")
        self.handle.close()
        self.handle = None
        self.rows = []

    def convert(self):
        with self.engine.connect() as connection:
            self.connection = connection
            table = ReflectedEntryTable(self.engine, connection)

            page = 1
            while True:
                entry_processed = False
                for entry in table.get_entries(page=page):
                    # print(entry)
                    self.write(entry)
                    entry_processed = True

                page += 1
                if not entry_processed:
                    break

        self.close()


class Db2JSONParser(object):
    def parse(self):
        parser = argparse.ArgumentParser(description="Database to JSON files converter")
        parser.add_argument("--db", default="places.db", help="DB to be scanned")
        parser.add_argument("--output-dir", default="json", help="Output directory")
        parser.add_argument(
            "--rows-max", default=1000, action="store_true", help="Number of rows per file"
        )
        parser.add_argument("-f", "--file-name-prefix", default="entries", help="file name prefix")
        parser.add_argument("-v", "--verbosity", help="Verbosity level")

        args = parser.parse_args()

        return parser, args


def main():
    parser = Db2JSONParser()
    parser, args = parser.parse()

    start_time = time.time()

    f = Db2JSON(
        input_db=args.db,
        output_dir=args.output_dir,
        format=args.file_name_prefix,
        rows_max=args.rows_max,
    )
    f.convert()

    print_time_diff(start_time)


if __name__ == "__main__":
    main()
