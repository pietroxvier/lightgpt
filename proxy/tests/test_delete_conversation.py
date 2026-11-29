# Copyright 2026 chatgpt-to-openai-api contributors.
"""Tests for server-side and local conversation deletion."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from typing import Any

from app import engine
from app.accounts import AccountPool
from app.chatgpt import AccountSession
from app.store import ConvRef, ConversationStore


def _make_session_dict(identity: str = "user-del-1", email: str = "del@example.com") -> dict[str, Any]:
    return {
        "identity": identity,
        "cookies": {"__Secure-next-auth.session-token": "cookie-1"},
        "raw_cookie_lines": [],
        "session": {
            "accessToken": "tok-1",
            "expires": "2099-01-01T00:00:00.000Z",
            "user": {"id": identity, "email": email},
            "account": {"id": "acct-1", "planType": "plus"},
        },
    }


class _DeleteStubAccount(AccountSession):
    def __init__(self) -> None:
        super().__init__(_make_session_dict())
        self.deleted_ids: list[str] = []

    async def delete_conversation(self, conversation_id: str) -> bool:
        self.deleted_ids.append(conversation_id)
        return True


class TestDeleteConversation(unittest.TestCase):
    """Verify ConversationStore and engine.delete_conversation."""

    def test_store_and_engine_delete_conversation(self) -> None:
        """Deleting a conversation removes it remotely and cleans local SQLite."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = ConversationStore(db_path=Path(tmpdir) / "test.db")
            ref = ConvRef(
                account_identity="user-del-1",
                conversation_id="conv-abc-123",
                parent_id="parent-1",
                turns=2,
                updated=1000.0,
            )
            store.record_turn(["h1", "h2"], ref)
            assert store.get_conversation_owner("conv-abc-123") == "user-del-1"
            convs = store.list_conversations()
            assert len(convs) == 1
            assert convs[0]["id"] == "conv-abc-123"

            pool = AccountPool()
            acct = _DeleteStubAccount()
            pool.register(acct)

            result = asyncio.run(
                engine.delete_conversation("conv-abc-123", pool, store=store),
            )
            assert store.get_conversation_owner("conv-abc-123") is None
            assert store.list_conversations() == []
            store._get_conn().close()

        assert result["deleted"] is True
        assert result["remote_deleted"] is True
        assert result["local_rows_removed"] == 2
        assert acct.deleted_ids == ["conv-abc-123"]


if __name__ == "__main__":
    unittest.main()
