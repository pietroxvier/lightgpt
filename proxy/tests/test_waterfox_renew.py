# Copyright 2026 chatgpt-to-openai-api contributors.
"""Regression tests for automatic Waterfox session renewal on account failure."""

from __future__ import annotations

import asyncio
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

from app import config, engine
from app.accounts import AccountPool
from app.adapters import HistoryItem, ParsedRequest
from app.chatgpt import AccountSession, ChatGPTError
from app.waterfox_renew import extract_waterfox_cookies

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

TEST_EMAIL = "renew@example.com"
TEST_UID = "user-wf-1"


def _make_fake_session_dict(token: str = "tok-1") -> dict[str, Any]:
    return {
        "identity": TEST_UID,
        "cookies": {"__Secure-next-auth.session-token": "cookie-1"},
        "raw_cookie_lines": [],
        "session": {
            "accessToken": token,
            "expires": "2099-01-01T00:00:00.000Z",
            "user": {"id": TEST_UID, "email": TEST_EMAIL},
            "account": {"id": "acct-1", "planType": "plus"},
        },
    }


class _FailingThenWorkingAccount(AccountSession):
    def __init__(self) -> None:
        super().__init__(_make_fake_session_dict())
        self.fail_models = True
        self.calls = 0

    async def models(self) -> list[dict[str, Any]]:
        self.calls += 1
        if self.fail_models:
            msg = "models failed"
            raise ChatGPTError(403, msg)
        return [{"slug": "auto"}]

    async def stream_conversation(
        self,
        **kwargs: object,
    ) -> AsyncIterator[dict[str, Any]]:
        del kwargs
        yield {
            "conversation_id": "conv-1",
            "message": {
                "id": "msg-1",
                "author": {"role": "assistant"},
                "content": {"content_type": "text", "parts": ["Recovered!"]},
                "status": "finished_successfully",
                "end_turn": True,
                "metadata": {"message_type": "next"},
            },
        }
        yield {"type": "done"}


class TestWaterfoxRenew(unittest.TestCase):
    """Verify cookie extraction and auto-renewal retry in engine.run_turn."""

    def test_extract_waterfox_cookies_filters_and_formats(self) -> None:
        """Only chatgpt.com/openai.com cookies are extracted in Netscape format."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cookies.sqlite"
            conn = sqlite3.connect(db_path)
            conn.execute(
                """
                CREATE TABLE moz_cookies (
                    host TEXT,
                    path TEXT,
                    isSecure INTEGER,
                    expiry INTEGER,
                    name TEXT,
                    value TEXT,
                    isHttpOnly INTEGER
                )
                """,
            )
            conn.executemany(
                "INSERT INTO moz_cookies VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (".chatgpt.com", "/", 1, 2000000000, "cf_clearance", "abc", 1),
                    ("openai.com", "/auth", 1, 2000000000, "oai_id", "xyz", 0),
                    ("example.com", "/", 0, 2000000000, "other", "ignore", 0),
                ],
            )
            conn.commit()
            conn.close()

            cookies, lines = extract_waterfox_cookies(db_path)

        assert cookies == {"cf_clearance": "abc", "oai_id": "xyz"}
        assert len(lines) == 2
        assert lines[0].startswith("openai.com\tFALSE\t/auth\tTRUE\t")
        assert lines[1].startswith("#HttpOnly_.chatgpt.com\tTRUE\t/\tTRUE\t")

    def test_run_turn_auto_renews_and_retries_on_models_failed(self) -> None:
        """When all accounts fail with non-429, renew_from_waterfox revives and retries."""
        pool = AccountPool(allow_waterfox_renew=True)
        acct = _FailingThenWorkingAccount()
        pool.register(acct)
        parsed = ParsedRequest(
            model_requested="auto",
            system_text="",
            stream=False,
            items=[HistoryItem(role="user", text="hi")],
        )

        async def _fake_renew(target_pool: AccountPool, *, force: bool = False) -> bool:
            del force
            assert target_pool is pool
            acct.fail_models = False
            acct.cooldown_until = 0.0
            return True

        with (
            patch.object(config, "WATERFOX_AUTO_RENEW", True),
            patch("app.engine.renew_from_waterfox", side_effect=_fake_renew) as mock_renew,
        ):
            result = asyncio.run(engine.collect(parsed, pool))

        assert mock_renew.await_count == 1
        assert result.text == "Recovered!"
        assert acct.calls == 2

    def test_run_turn_skips_renew_when_pool_disallows(self) -> None:
        """Isolated test pools with allow_waterfox_renew=False do not auto-renew."""
        pool = AccountPool(allow_waterfox_renew=False)
        acct = _FailingThenWorkingAccount()
        pool.register(acct)
        parsed = ParsedRequest(
            model_requested="auto",
            system_text="",
            stream=False,
            items=[HistoryItem(role="user", text="hi")],
        )

        with (
            patch("app.engine.renew_from_waterfox", new_callable=AsyncMock) as mock_renew,
            self.assertRaises(engine.EngineError),
        ):
            asyncio.run(engine.collect(parsed, pool))

        assert mock_renew.await_count == 0


if __name__ == "__main__":
    unittest.main()
