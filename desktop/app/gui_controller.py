"""GUI controller bridging ApplicationContainer and the Qt desktop UI."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.container import ApplicationContainer
from core.models import AppSettings, Conversation, Message


class GUIController:
    def __init__(self, container: ApplicationContainer) -> None:
        self.container = container
        self.chat_service = container.chat_service
        self.current_conversation: Conversation | None = None
        self.current_folder: str = "Todas"

    def ensure_active_conversation(self) -> Conversation:
        if self.current_conversation is not None:
            return self.current_conversation
        convs = self.chat_service.list_conversations()
        if convs:
            self.current_conversation = convs[0]
        else:
            self.current_conversation = self.chat_service.create_conversation()
        return self.current_conversation

    def new_conversation(self, folder: str = "Geral") -> Conversation:
        target_folder = folder if folder and folder != "Todas" else "Geral"
        self.current_conversation = self.chat_service.create_conversation(folder=target_folder)
        return self.current_conversation

    def select_conversation(self, conv_id: str) -> Conversation | None:
        conv = self.container.conversation_repo.get(conv_id)
        if conv is not None:
            self.current_conversation = conv
        return conv

    def delete_conversation(self, conv_id: str) -> bool:
        conv = self.container.conversation_repo.get(conv_id)
        if conv is not None:
            deleted = self.chat_service.delete_conversation(conv)
        else:
            deleted = self.container.conversation_repo.delete(conv_id)
        if self.current_conversation and self.current_conversation.id == conv_id:
            self.current_conversation = None
            self.ensure_active_conversation()
        return deleted

    def list_folders(self) -> list[str]:
        return ["Todas", *self.container.conversation_repo.list_folders()]

    def add_folder(self, name: str) -> list[str]:
        self.container.conversation_repo.add_folder(name)
        return self.list_folders()

    def list_conversations(self, folder: str | None = None) -> list[Conversation]:
        return self.chat_service.list_conversations(folder=folder or self.current_folder)

    def send_user_message(
        self,
        text: str,
        on_delta: Callable[[str], None] | None = None,
    ) -> Message:
        conv = self.ensure_active_conversation()
        return self.chat_service.send_message(conv, text, on_delta=on_delta)

    def get_settings(self) -> AppSettings:
        return self.chat_service.get_settings()

    def save_settings(self, settings: AppSettings) -> AppSettings:
        return self.chat_service.update_settings(settings)

    def get_proxy_health(self) -> dict[str, Any]:
        return self.container.provider.health()

    def list_models(self) -> list[str]:
        return self.container.provider.list_models()
