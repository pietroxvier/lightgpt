"""Chat orchestration service managing conversations, folders, and streaming responses."""
from __future__ import annotations

from collections.abc import Callable

from core.models import AppSettings, Conversation, Message
from providers.base_provider import BaseProvider
from storage.conversation_repo import ConversationRepository
from storage.settings_repo import SettingsRepository


class ChatService:
    def __init__(
        self,
        settings_repo: SettingsRepository,
        conversation_repo: ConversationRepository,
        provider: BaseProvider,
    ) -> None:
        self.settings_repo = settings_repo
        self.conversation_repo = conversation_repo
        self.provider = provider

    def get_settings(self) -> AppSettings:
        return self.settings_repo.load()

    def update_settings(self, settings: AppSettings) -> AppSettings:
        self.settings_repo.save(settings)
        if hasattr(self.provider, "base_url"):
            self.provider.base_url = settings.base_url
        if hasattr(self.provider, "api_key"):
            self.provider.api_key = settings.api_key
        return settings

    def list_conversations(self, folder: str | None = None) -> list[Conversation]:
        convs = self.conversation_repo.list_conversations()
        if folder and folder != "Todas":
            return [c for c in convs if c.folder == folder]
        return convs

    def create_conversation(self, folder: str = "Geral", model: str | None = None) -> Conversation:
        settings = self.get_settings()
        conv = Conversation.create_new(
            model=model or settings.default_model,
            system_prompt=settings.system_prompt,
            folder=folder,
            reasoning_effort=settings.default_reasoning_effort,
        )
        return self.conversation_repo.save(conv)

    def delete_conversation(self, conv: Conversation) -> bool:
        if conv.messages:
            settings = self.get_settings()
            payload_messages: list[dict[str, str]] = []
            sys_prompt = (conv.system_prompt or settings.system_prompt or "").strip()
            if sys_prompt:
                payload_messages.append({"role": "system", "content": sys_prompt})
            for m in conv.messages:
                payload_messages.append({"role": m.role, "content": m.content})
            self.provider.delete_conversation_by_messages(payload_messages)
        return self.conversation_repo.delete(conv.id)

    def send_message(
        self,
        conv: Conversation,
        user_text: str,
        on_delta: Callable[[str], None] | None = None,
    ) -> Message:
        clean = (user_text or "").strip()
        if not clean:
            raise ValueError("Empty message")

        conv.messages.append(Message(role="user", content=clean))
        if conv.title == "Nova conversa" or not conv.title.strip():
            conv.title = clean[:48]
        self.conversation_repo.save(conv)

        settings = self.get_settings()
        payload_messages: list[dict[str, str]] = []
        sys_prompt = (conv.system_prompt or settings.system_prompt or "").strip()
        if sys_prompt:
            payload_messages.append({"role": "system", "content": sys_prompt})
        for m in conv.messages:
            payload_messages.append({"role": m.role, "content": m.content})

        reply_text = self.provider.chat(
            messages=payload_messages,
            model=conv.model or settings.default_model,
            stream=settings.stream_enabled,
            on_delta=on_delta,
            reasoning_effort=conv.reasoning_effort or settings.default_reasoning_effort,
        )
        assistant_msg = Message(role="assistant", content=reply_text)
        conv.messages.append(assistant_msg)
        self.conversation_repo.save(conv)
        return assistant_msg
