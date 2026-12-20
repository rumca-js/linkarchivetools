from datetime import datetime, timedelta
from sqlalchemy import delete as sa_delete, select

from ..model.definitions import SourceOperationalData, SourcesTable
from .ormservice import OrmService


class SourceDataService(OrmService):
    model_class = SourceOperationalData

    def __init__(self, session=None, *, connection=None, default_fetch_period_s=3600):
        super().__init__(session=session, connection=connection)
        self.default_fetch_period_s = default_fetch_period_s

    def get_source_data(self, source):
        return self.session.scalar(
            select(SourceOperationalData)
            .where(SourceOperationalData.source_id == source.id)
            .limit(1)
        )

    def mark_read(self, source, url_obj=None):
        op_data = self.get_source_data(source)

        new_data = {}
        new_data["date_fetched"] = datetime.now()
        new_data["source_id"] = source.id
        new_data["number_of_entries"] = 0
        new_data["import_seconds"] = 0

        if url_obj:
            response = url_obj.get_response()

            if response is not None:
                new_data["page_hash"] = url_obj.get_hash()
                new_data["body_hash"] = url_obj.get_body_hash()
                new_data["number_of_entries"] = len(url_obj.get_entries())
                if response.is_valid():
                    new_data["consecutive_errors"] = 0
                    new_data["date_successful_fetch"] = datetime.now()

        try:
            if op_data:
                for key, value in new_data.items():
                    setattr(op_data, key, value)
                self._finish_write()
                return op_data.id
            else:
                op_data = SourceOperationalData(**new_data)
                self.session.add(op_data)
                self._finish_write()
                return op_data.id
        except Exception as E:
            E_str = str(E)
            print(f"Error for data {new_data} {E_str}")

    def reset_hashes(self, source):
        op_data = self.get_source_data(source)

        if op_data:
            op_data.page_hash = None
            op_data.body_hash = None
            self._finish_write()
            return op_data.id

    def is_update_needed(self, source):
        """
        - if there is no fetch data - it is time for update
        - if it was fetched earlier than minute ago, it is not time for an update
        - if last successful fetch was not in fetch_period, it is time to update

        Scenarios:
         - youtube sometimes break RSS feeds for a long period of time. We can swamp
           it with requests, might be too often
         - there is some problem with RSS, should be fetched again, so consecutive check after 10 minutes could be benficial
        """
        if not source.enabled:
            return False

        this_source_data = self.get_source_data(source)
        if this_source_data:
            date_fetched = this_source_data.date_fetched
            if date_fetched is None:
                return True

            fetch_period_s = self.default_fetch_period_s
            if source.fetch_period and source.fetch_period > 0:
                fetch_period_s = source.fetch_period

            min10 = 10 * 60

            diff_fetch = datetime.now() - date_fetched
            if (
                fetch_period_s > min10 and diff_fetch.total_seconds() < min10
            ):  # 10 minutes
                return False

            date_successful_fetch = this_source_data.date_successful_fetch
            if date_successful_fetch is None:
                return True

            diff_successful_fetch = datetime.now() - date_successful_fetch
            if diff_successful_fetch < timedelta(seconds=fetch_period_s):
                return False

        return True

    def error(self, source):
        source_data = self.get_source_data(source)
        errors = (source_data.consecutive_errors or 0) if source_data else 0
        errors += 1

        if source_data:
            source_data.consecutive_errors = errors
            self._finish_write()
            return source_data.id
        else:
            source_data = SourceOperationalData(
                source_id=source.id,
                consecutive_errors=errors,
            )
            self.session.add(source_data)
            self._finish_write()
            return source_data.id

    def get_update_seconds(self, source):
        this_source_data = self.get_source_data(source)
        if this_source_data and this_source_data.date_fetched is not None:
            diff = datetime.now() - this_source_data.date_fetched
            return diff.total_seconds()

        return 0

    def delete(self, source):
        self.session.execute(
            sa_delete(SourceOperationalData).where(
                SourceOperationalData.source_id == source.id
            )
        )
        self._finish_write()

    def cleanup(self):
        op_datas = list(self.session.scalars(select(SourceOperationalData)))
        for op_data in op_datas:
            if (
                op_data.source_id is None
                or self.session.get(SourcesTable, op_data.source_id) is None
            ):
                self.session.delete(op_data)
        self._finish_write()
