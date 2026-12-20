from datetime import datetime
from sqlalchemy import delete as sa_delete, select

from ..model.definitions import LinkDataModel, SocialData
from .ormservice import OrmService


class SocialDataService(OrmService):
    model_class = SocialData

    def get(self, entry_id):
        return self.session.scalar(
            select(SocialData).where(SocialData.entry_id == entry_id).limit(1)
        )

    def add(self, entry_id, social_data):
        existing_social_data = self.get(entry_id)

        data = dict(social_data)
        data["entry_id"] = entry_id
        data["date_updated"] = datetime.now()

        if not self.is_valid(data):
            return None

        allowed_columns = {col.key for col in SocialData.__table__.columns} - {"id"}
        filtered = {k: v for k, v in data.items() if k in allowed_columns}

        if existing_social_data:
            for key, value in filtered.items():
                setattr(existing_social_data, key, value)
            self._finish_write()
            return existing_social_data.id
        else:
            instance = SocialData(**filtered)
            self.session.add(instance)
            self._finish_write()
            return instance.id

    def is_valid(self, social_data_json):
        valid = False
        for key, value in social_data_json.items():
            if key is not None and value is not None:
                valid = True
        return valid

    def delete(self, entry_id):
        self.session.execute(
            sa_delete(SocialData).where(SocialData.entry_id == entry_id)
        )
        self._finish_write()

    def cleanup(self):
        social_datas = list(self.session.scalars(select(SocialData)))
        for social_data in social_datas:
            if (
                social_data.entry_id is None
                or self.session.get(LinkDataModel, social_data.entry_id) is None
            ):
                self.session.delete(social_data)
        self._finish_write()
