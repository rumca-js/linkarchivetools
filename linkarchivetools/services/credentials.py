"""Credentials service for managing stored integration credentials."""

from typing import Any, Dict, List, Optional

from sqlalchemy import select

from ..model.definitions import Credentials
from .ormservice import OrmService


class CredentialsService(OrmService):
    """Domain and persistence service for ``Credentials`` records."""

    model_class = Credentials

    def list_credentials(
        self,
        order_by: str = "name",
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[Credentials]:
        """Return credential records ordered by name (default) or id."""
        stmt = select(Credentials)
        if order_by == "id":
            stmt = stmt.order_by(Credentials.id.asc())
        else:
            stmt = stmt.order_by(Credentials.name.asc())

        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        return list(self.session.scalars(stmt).all())

    def get_credential(self, credential_id: int) -> Optional[Credentials]:
        """Retrieve a credential by primary key ID."""
        return self.get(credential_id)

    def get_by_name(self, name: str) -> Optional[Credentials]:
        """Retrieve a credential by its unique name."""
        stmt = select(Credentials).where(Credentials.name == name)
        return self.session.scalar(stmt)

    def create_credential(self, data: Dict[str, Any]) -> Credentials:
        """Validate and create a new credential record."""
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Credential name is required.")

        if self.get_by_name(name):
            raise ValueError(f"A credential named '{name}' already exists.")

        credential = Credentials(
            name=name,
            username=(data.get("username") or "").strip(),
            password=data.get("password") or "",
            credential_type=(data.get("credential_type") or "").strip(),
            secret=data.get("secret") or "",
            token=data.get("token") or "",
            user_id=data.get("user_id", 1),
        )
        self.session.add(credential)
        self._finish_write()
        return credential

    def update_credential(
        self, credential_id: int, data: Dict[str, Any]
    ) -> Credentials:
        """Validate and update an existing credential record."""
        credential = self.get_credential(credential_id)
        if not credential:
            raise ValueError(f"Credential with id={credential_id} not found.")

        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Credential name is required.")

        existing = self.get_by_name(name)
        if existing and existing.id != credential_id:
            raise ValueError(f"A credential named '{name}' already exists.")

        credential.name = name
        credential.username = (data.get("username") or "").strip()
        credential.credential_type = (data.get("credential_type") or "").strip()
        if data.get("password"):
            credential.password = data["password"]
        if data.get("secret"):
            credential.secret = data["secret"]
        if data.get("token"):
            credential.token = data["token"]

        self._finish_write()
        return credential

    def delete_credential(self, credential_id: int) -> bool:
        """Delete a credential by ID; return False if not found."""
        credential = self.get_credential(credential_id)
        if not credential:
            return False

        self.session.delete(credential)
        self._finish_write()
        return True
