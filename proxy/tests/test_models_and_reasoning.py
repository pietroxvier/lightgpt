# Copyright 2026 chatgpt-to-openai-api contributors.
"""Tests for ChatGPT-only model filtering and thinking_effort forwarding."""

from __future__ import annotations

import asyncio
import unittest

from app.adapters import (
    map_model,
    parse_chat_request,
    parse_responses_request,
    public_models,
)
from app.chatgpt import _conversation_body


class TestModelsAndReasoning(unittest.TestCase):
    """Verify -wm filtering and reasoning_effort -> thinking_effort mapping."""

    def test_public_models_excludes_work_and_hidden_models(self) -> None:
        """Only consumer ChatGPT models are exposed via /v1/models."""
        payload = [
            {"slug": "gpt-5-6-instant", "tags": ["history_off_approved"]},
            {"slug": "gpt-5-6-thinking", "tags": ["history_off_approved"]},
            {"slug": "gpt-6-instant", "tags": ["history_off_approved"]},
            {"slug": "gpt-6-thinking", "tags": ["history_off_approved"]},
            {"slug": "gpt-6-astra-wm", "tags": ["history_off_approved"]},
            {"slug": "gpt-5.6-luna-wm", "tags": ["history_off_approved"]},
            {
                "slug": "chatgpt_alpha_model_external_access_reserved_gate_13",
                "tags": ["history_off_approved", "hidden"],
            },
        ]
        ids = [m["id"] for m in public_models(payload)]
        assert ids == [
            "auto",
            "gpt-5-6-instant",
            "gpt-5-6-thinking",
            "gpt-6-instant",
            "gpt-6-thinking",
        ]

    def test_map_model_gpt6_prefers_chatgpt_slug(self) -> None:
        """Alias gpt-6 resolves to gpt-6 rather than a -wm work model."""
        live = {"auto", "gpt-5-6", "gpt-6", "gpt-6-astra-wm"}
        assert map_model("gpt-6", live) == "gpt-6"

    def test_parse_reasoning_effort_and_conversation_body(self) -> None:
        """Chat and Responses requests map reasoning_effort to thinking_effort."""
        chat_high = asyncio.run(
            parse_chat_request(
                {
                    "model": "gpt-6-thinking",
                    "reasoning_effort": "high",
                    "messages": [{"role": "user", "content": "hi"}],
                },
            ),
        )
        assert chat_high.thinking_effort == "extended"

        chat_low = asyncio.run(
            parse_chat_request(
                {
                    "model": "gpt-5-6-thinking",
                    "reasoning_effort": "low",
                    "messages": [{"role": "user", "content": "hi"}],
                },
            ),
        )
        assert chat_low.thinking_effort == "standard"

        resp_high, _, _ = asyncio.run(
            parse_responses_request(
                {
                    "model": "gpt-6-thinking",
                    "reasoning": {"effort": "high"},
                    "input": "hi",
                },
            ),
        )
        assert resp_high.thinking_effort == "extended"

        body_with = _conversation_body(
            "hi",
            None,
            "parent-1",
            "gpt-6-thinking",
            thinking_effort="extended",
        )
        assert body_with["thinking_effort"] == "extended"

        body_without = _conversation_body("hi", None, "parent-1", "gpt-6-instant")
        assert "thinking_effort" not in body_without


if __name__ == "__main__":
    unittest.main()
