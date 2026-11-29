"""Dependency injection container for LightGPT."""
from __future__ import annotations

from pathlib import Path

from core.chat_service import ChatService
from providers.openai_compatible import OpenAICompatibleProvider
from storage.conversation_repo import ConversationRepository
from storage.settings_repo import SettingsRepository


class ApplicationContainer:
    def __init__(self, base_dir: Path | str | None = None) -> None:
        self.base_dir = Path(base_dir) if base_dir else Path(__file__).resolve().parent.parent
        self.settings_repo = SettingsRepository(self.base_dir / "config.json")
        self.conversation_repo = ConversationRepository(self.base_dir / "chat_data")
        settings = self.settings_repo.load()
        self.provider = OpenAICompatibleProvider(
            base_url=settings.base_url,
            api_key=settings.api_key,
        )
        self.chat_service = ChatService(
            settings_repo=self.settings_repo,
            conversation_repo=self.conversation_repo,
            provider=self.provider,
        )
