"""Base interface for LLM providers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from typing import Any


class BaseProvider(ABC):
    @abstractmethod
    def list_models(self) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def health(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, str]],
        model: str = "auto",
        stream: bool = True,
        on_delta: Callable[[str], None] | None = None,
        reasoning_effort: str = "",
    ) -> str:
        raise NotImplementedError

    def delete_conversation_by_messages(
        self,
        messages: list[dict[str, str]],
    ) -> bool:
        del messages
        return False
