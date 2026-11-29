"""Domain models for LightGPT conversations, messages, and settings."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Message:
    role: str
    content: str
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "content": self.content}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        return cls(
            role=str(data.get("role", "user")),
            content=str(data.get("content", "")),
        )


@dataclass
class Conversation:
    id: str
    title: str = "Nova conversa"
    model: str = "auto"
    system_prompt: str = (
        "Você é um assistente útil, objetivo e bem organizado. "
        "Responda em português, de forma clara e direta."
    )
    messages: list[Message] = field(default_factory=list)
    folder: str = "Geral"
    reasoning_effort: str = ""
    updated_at: str = field(default_factory=utc_now_iso)

    @classmethod
    def create_new(
        cls,
        model: str = "auto",
        system_prompt: str = "",
        folder: str = "Geral",
        reasoning_effort: str = "",
    ) -> Conversation:
        cid = f"conv_{int(time.time() * 1000)}"
        return cls(
            id=cid,
            title="Nova conversa",
            model=model or "auto",
            system_prompt=system_prompt
            or (
                "Você é um assistente útil, objetivo e bem organizado. "
                "Responda em português, de forma clara e direta."
            ),
            messages=[],
            folder=folder or "Geral",
            reasoning_effort=reasoning_effort or "",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "model": self.model,
            "system_prompt": self.system_prompt,
            "messages": [m.to_dict() for m in self.messages],
            "folder": self.folder,
            "reasoning_effort": self.reasoning_effort,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Conversation:
        raw_msgs = data.get("messages") or []
        msgs = [Message.from_dict(m) for m in raw_msgs if isinstance(m, dict)]
        return cls(
            id=str(data.get("id", f"conv_{int(time.time() * 1000)}")),
            title=str(data.get("title", "Nova conversa")),
            model=str(data.get("model", "auto")),
            system_prompt=str(
                data.get(
                    "system_prompt",
                    "Você é um assistente útil, objetivo e bem organizado. Responda em português, de forma clara e direta.",
                )
            ),
            messages=msgs,
            folder=str(data.get("folder", "Geral")),
            reasoning_effort=str(data.get("reasoning_effort", "")),
            updated_at=str(data.get("updated_at", utc_now_iso())),
        )


@dataclass
class AppSettings:
    base_url: str = "http://127.0.0.1:4035"
    api_key: str = "dummy-key"
    default_model: str = "auto"
    default_reasoning_effort: str = ""
    stream_enabled: bool = True
    system_prompt: str = (
        "Você é um assistente útil, objetivo e bem organizado. "
        "Responda em português, de forma clara e direta."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_url": self.base_url,
            "api_key": self.api_key,
            "default_model": self.default_model,
            "default_reasoning_effort": self.default_reasoning_effort,
            "stream_enabled": self.stream_enabled,
            "system_prompt": self.system_prompt,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppSettings:
        return cls(
            base_url=str(data.get("base_url", "http://127.0.0.1:4035")).rstrip("/"),
            api_key=str(data.get("api_key", "dummy-key")),
            default_model=str(data.get("default_model", "auto")),
            default_reasoning_effort=str(data.get("default_reasoning_effort", "")),
            stream_enabled=bool(data.get("stream_enabled", True)),
            system_prompt=str(
                data.get(
                    "system_prompt",
                    "Você é um assistente útil, objetivo e bem organizado. Responda em português, de forma clara e direta.",
                )
            ),
        )
