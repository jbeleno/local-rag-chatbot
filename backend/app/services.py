"""Builds the parts of the app and connects them."""

import logging
import threading
from dataclasses import dataclass

from app.answering.service import Answerer
from app.answering.web_search import DuckDuckGoSearch, WebSearch
from app.conversations.chat import Chat
from app.conversations.store import ConversationStore
from app.core.config import Settings
from app.db.database import Database
from app.db.migrate import upgrade_database
from app.documents.indexer import Indexer
from app.documents.library import Library
from app.documents.storage import FileStore
from app.legacy import import_legacy_documents
from app.providers.connect import Connect, connector
from app.providers.keys import KeyVault, SystemKeychain
from app.providers.service import Providers
from app.providers.store import ProviderStore
from app.retrieval.models import Embedder, OnnxEmbedder, OnnxReranker, Reranker
from app.retrieval.retriever import Retriever, RetrieverOptions
from app.retrieval.store import PassageStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Models:
    """What the tests replace: what needs a download, the network or the keychain."""

    embedder: Embedder
    reranker: Reranker | None
    connect: Connect
    vault: KeyVault
    web: WebSearch | None

    @classmethod
    def from_settings(cls, settings: Settings) -> "Models":
        return cls(
            embedder=OnnxEmbedder(),
            reranker=OnnxReranker() if settings.enable_reranking else None,
            connect=connector(settings),
            vault=SystemKeychain(),
            web=DuckDuckGoSearch(settings.web_search_max_results)
            if settings.web_search_enabled
            else None,
        )


class Services:
    def __init__(self, settings: Settings, models: Models):
        self.settings = settings
        self.models = models
        settings.memory_db_path.parent.mkdir(parents=True, exist_ok=True)
        upgrade_database(settings.database_url)
        self.database = Database(settings.database_url)
        files = FileStore(settings.documents_dir)
        self.library = Library(self.database, files)
        self.indexer = Indexer(self.database, files, models.embedder, settings.chunk_size)
        options = RetrieverOptions(
            settings.search_candidates, settings.top_k_results, settings.min_relevance
        )
        retriever = Retriever(
            PassageStore(self.database),
            models.embedder,
            models.reranker,
            self.indexer.signature,
            options,
        )
        self.answerer = Answerer(retriever, models.web)
        self.providers = Providers(
            settings, ProviderStore(self.database), models.vault, models.connect
        )
        self.conversations = ConversationStore(self.database)
        self.chat = Chat(
            self.answerer, self.conversations, settings.max_history_length, settings.memory_enabled
        )

    def start(self) -> None:
        import_legacy_documents(
            self.library, self.settings.documents_dir, self.settings.chroma_persist_dir
        )
        self.indexer.start()
        threading.Thread(target=self._warm_up, name="warm-up", daemon=True).start()

    def stop(self) -> None:
        self.indexer.stop()
        self.database.dispose()

    def _warm_up(self) -> None:
        """Load the search models now, so the first question does not wait for them."""
        try:
            self.models.embedder.embed_query("warm up")
            if self.models.reranker:
                self.models.reranker.score("warm up", ["warm up"])
        except Exception as error:
            logger.warning("The search models are not ready yet: %s", error)
