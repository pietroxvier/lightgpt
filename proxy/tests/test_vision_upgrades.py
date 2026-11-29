# Copyright 2026 chatgpt-to-openai-api contributors.
"""Regression tests for canon() attachment hashing, parallel uploads, and resp_ deletion."""

from __future__ import annotations

import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from typing import Any

from PIL import Image

from app import engine
from app.accounts import AccountPool
from app.adapters import HistoryItem, ImageInput
from app.chatgpt import AccountSession, ChatGPTError
from app.store import ConvRef, ConversationStore, ResponseRecord


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color).save(buf, format="PNG")
    return buf.getvalue()


def _make_session_dict(identity: str = "user-vis-1", email: str = "vis@example.com") -> dict[str, Any]:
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


class _UploadAndDeleteStubAccount(AccountSession):
    def __init__(self, *, fail_first: bool = False) -> None:
        super().__init__(_make_session_dict())
        self.fail_first = fail_first
        self.deleted_ids: list[str] = []

    async def ensure_token(self) -> str:
        return self.access_token

    async def http(self) -> Any:
        return None

    async def upload_file(
        self,
        name: str,
        data: bytes,
        mime: str,
        *,
        is_image: bool,
    ) -> str:
        del data, mime, is_image
        if name == "img1.png":
            await asyncio.sleep(0.05)
            if self.fail_first:
                msg = "boom"
                raise ChatGPTError(502, msg)
            return "fid-1"
        await asyncio.sleep(0.01)
        return "fid-2"

    async def delete_conversation(self, conversation_id: str) -> bool:
        self.deleted_ids.append(conversation_id)
        return True


class TestVisionUpgrades(unittest.TestCase):
    """Verify T1 and T2 proxy upgrades for multi-image vision workflows."""

    def test_canon_distinguishes_same_size_different_images(self) -> None:
        """Same-filename, same-byte-length images with distinct bytes produce distinct canon()."""
        item_a = HistoryItem(
            role="user",
            text="check",
            images=[ImageInput(filename="image.png", mime="image/png", data=b"AAAA")],
        )
        item_b = HistoryItem(
            role="user",
            text="check",
            images=[ImageInput(filename="image.png", mime="image/png", data=b"BBBB")],
        )
        assert item_a.canon() != item_b.canon()
        plain = HistoryItem(role="user", text="hi")
        assert plain.canon() == "hi"

    def test_upload_inputs_parallel_preserves_order_and_fails_cleanly(self) -> None:
        """Parallel uploads preserve input order even when second image finishes faster."""
        p1 = _png_bytes((200, 10, 10))
        p2 = _png_bytes((10, 10, 200))
        items = [
            HistoryItem(
                role="user",
                text="compare",
                images=[
                    ImageInput(filename="img1.png", mime="image/png", data=p1),
                    ImageInput(filename="img2.png", mime="image/png", data=p2),
                ],
            ),
        ]
        acct_ok = _UploadAndDeleteStubAccount(fail_first=False)
        pointers, attachments = asyncio.run(engine._upload_inputs(acct_ok, items))
        assert attachments == []
        assert [p["asset_pointer"] for p in pointers] == [
            "file-service://fid-1",
            "file-service://fid-2",
        ]

        acct_fail = _UploadAndDeleteStubAccount(fail_first=True)
        with self.assertRaises(ChatGPTError):
            asyncio.run(engine._upload_inputs(acct_fail, items))

    def test_delete_conversation_accepts_response_id(self) -> None:
        """Passing resp_... resolves the underlying conversation_id and deletes it."""
        with tempfile.TemporaryDirectory() as tmpdir:
            store = ConversationStore(db_path=Path(tmpdir) / "vis.db")
            try:
                ref = ConvRef(
                    account_identity="user-vis-1",
                    conversation_id="conv-vis-999",
                    parent_id="parent-1",
                    turns=1,
                    updated=1000.0,
                )
                store.record_turn(["h1"], ref)
                store.put_response(
                    ResponseRecord(
                        response_id="resp_test1",
                        account_identity="user-vis-1",
                        conversation_id="conv-vis-999",
                        parent_id="parent-1",
                        model="gpt-6-2-instant",
                        created=1000.0,
                    ),
                )

                pool = AccountPool()
                acct = _UploadAndDeleteStubAccount()
                pool.register(acct)

                res = asyncio.run(
                    engine.delete_conversation("resp_test1", pool, store=store),
                )
                missing = asyncio.run(
                    engine.delete_conversation("resp_unknown", pool, store=store),
                )
            finally:
                store._get_conn().close()

        assert res["deleted"] is True
        assert res["remote_deleted"] is True
        assert res["id"] == "conv-vis-999"
        assert acct.deleted_ids == ["conv-vis-999"]
        assert missing["deleted"] is False
        assert missing["remote_deleted"] is False


if __name__ == "__main__":
    unittest.main()
