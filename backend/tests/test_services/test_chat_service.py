"""Chat service."""
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.services.chat_service import ChatService


@pytest.fixture
def chat_service(rag):
    return ChatService(rag)


@pytest.mark.parametrize("memory", [True, False])
def test_chat_respects_memory_setting(chat_service, sample_session_id, monkeypatch, memory):
    monkeypatch.setattr(settings, "MEMORY_ENABLED", memory)
    result = chat_service.chat("Hola", sample_session_id)
    assert result["session_id"] == sample_session_id
    history = chat_service.get_conversation_history(sample_session_id)
    assert len(history) == (2 if memory else 0)


def test_chat_wraps_errors(chat_service, sample_session_id):
    with patch.object(chat_service.rag_service, "query_docs_only", side_effect=RuntimeError("x")):
        with pytest.raises(ValueError, match="Error processing chat"):
            chat_service.chat("Hola", sample_session_id)
