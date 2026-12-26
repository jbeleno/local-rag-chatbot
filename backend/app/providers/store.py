"""What the user decided about each provider. The keys are not here: see ``keys.py``."""

from app.db.database import Database
from app.db.models import ProviderSettings
from app.db.types import utcnow


class ProviderStore:
    def __init__(self, database: Database):
        self._database = database

    def all(self) -> dict[str, ProviderSettings]:
        with self._database.session() as session:
            return {row.provider: row for row in session.query(ProviderSettings)}

    def set_address(self, provider: str, address: str | None) -> None:
        with self._database.session() as session:
            row = session.get(ProviderSettings, provider) or ProviderSettings(provider=provider)
            row.base_url = address
            session.add(row)

    def accept(self, provider: str, receiver: str | None) -> None:
        """Remember who the user lets receive the questions, or forget it with None."""
        with self._database.session() as session:
            row = session.get(ProviderSettings, provider) or ProviderSettings(provider=provider)
            row.accepted_receiver = receiver
            row.accepted_at = utcnow() if receiver else None
            session.add(row)
