"""OpenAI-compatible client targeting the local LightGPT proxy on port 4035."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import requests

from providers.base_provider import BaseProvider

DEFAULT_MODELS = [
    "auto",
    "gpt-5-6",
    "gpt-5-6-instant",
    "gpt-5-6-thinking",
    "gpt-6",
    "gpt-6-instant",
    "gpt-6-thinking",
]


class OpenAICompatibleProvider(BaseProvider):
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:4035",
        api_key: str = "dummy-key",
        timeout: float = 120.0,
    ) -> None:
        self.base_url = (base_url or "http://127.0.0.1:4035").rstrip("/")
        self.api_key = api_key or "dummy-key"
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def health(self) -> dict[str, Any]:
        try:
            resp = requests.get(f"{self.base_url}/healthz", timeout=3.0)
            if resp.status_code == 200:
                return resp.json()
            return {"status": "unavailable", "http_status": resp.status_code}
        except requests.RequestException as e:
            return {"status": "offline", "error": str(e)}

    def list_models(self) -> list[str]:
        try:
            resp = requests.get(
                f"{self.base_url}/v1/models",
                headers=self._headers(),
                timeout=5.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                models = [
                    str(item["id"])
                    for item in (data.get("data") or [])
                    if isinstance(item, dict) and item.get("id")
                ]
                if models:
                    return models
        except requests.RequestException:
            pass
        return list(DEFAULT_MODELS)

    def chat(
        self,
        messages: list[dict[str, str]],
        model: str = "auto",
        stream: bool = True,
        on_delta: Callable[[str], None] | None = None,
        reasoning_effort: str = "",
    ) -> str:
        url = f"{self.base_url}/v1/chat/completions"
        payload: dict[str, Any] = {
            "model": model or "auto",
            "messages": messages,
            "stream": bool(stream),
        }
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        if not stream:
            resp = requests.post(
                url,
                headers=self._headers(),
                json=payload,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            body = resp.json()
            choices = body.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg = choices[0].get("message") or {}
                text = str(msg.get("content") or "")
                if on_delta and text:
                    on_delta(text)
                return text
            return ""

        collected: list[str] = []
        with requests.post(
            url,
            headers=self._headers(),
            json=payload,
            stream=True,
            timeout=self.timeout,
        ) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines(decode_unicode=True):
                if not raw_line:
                    continue
                line = raw_line.strip()
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if choices and isinstance(choices[0], dict):
                    delta = (choices[0].get("delta") or {}).get("content")
                    if isinstance(delta, str) and delta:
                        collected.append(delta)
                        if on_delta:
                            on_delta(delta)
        return "".join(collected)

    def delete_conversation_by_messages(
        self,
        messages: list[dict[str, str]],
    ) -> bool:
        if not messages:
            return False
        try:
            resp = requests.post(
                f"{self.base_url}/v1/conversations/delete-by-messages",
                headers=self._headers(),
                json={"messages": messages},
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                return bool(isinstance(data, dict) and data.get("deleted"))
        except requests.RequestException:
            pass
        return False
