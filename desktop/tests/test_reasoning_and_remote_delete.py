"""Tests for LightGPT Desktop reasoning_effort forwarding and remote deletion."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from core.chat_service import ChatService
from providers.base_provider import BaseProvider
from storage.conversation_repo import ConversationRepository
from storage.settings_repo import SettingsRepository


class _StubProvider(BaseProvider):
    def __init__(self) -> None:
        self.last_reasoning_effort: str = ""
        self.deleted_payloads: list[list[dict[str, str]]] = []

    def list_models(self) -> list[str]:
        return ["auto", "gpt-6-thinking"]

    def health(self) -> dict[str, Any]:
        return {"status": "ok", "accounts_available": 1}

    def chat(
        self,
        messages: list[dict[str, str]],
        model: str = "auto",
        stream: bool = True,
        on_delta=None,
        reasoning_effort: str = "",
    ) -> str:
        del messages, model, stream, on_delta
        self.last_reasoning_effort = reasoning_effort
        return "ok"

    def delete_conversation_by_messages(
        self,
        messages: list[dict[str, str]],
    ) -> bool:
        self.deleted_payloads.append(messages)
        return True


class TestReasoningAndRemoteDelete(unittest.TestCase):
    def test_send_message_and_delete_conversation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            settings_repo = SettingsRepository(root / "settings.json")
            conv_repo = ConversationRepository(root / "convs")
            provider = _StubProvider()
            svc = ChatService(settings_repo, conv_repo, provider)

            conv = svc.create_conversation(model="gpt-6-thinking")
            conv.reasoning_effort = "extended"
            svc.send_message(conv, "olá")
            assert provider.last_reasoning_effort == "extended"

            deleted = svc.delete_conversation(conv)
            assert deleted is True
            assert len(provider.deleted_payloads) == 1
            assert conv_repo.get(conv.id) is None


if __name__ == "__main__":
    unittest.main()
