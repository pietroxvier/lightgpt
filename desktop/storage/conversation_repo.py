"""Conversation repository storing JSON conversations and folder metadata in chat_data/."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.models import Conversation, utc_now_iso


class ConversationRepository:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.data_dir / ".meta.json"

    def load_meta(self) -> dict[str, Any]:
        if self.meta_path.exists():
            try:
                data = json.loads(self.meta_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    folders = data.get("folders")
                    if not isinstance(folders, list) or not folders:
                        folders = ["Geral"]
                    elif "Geral" not in folders:
                        folders.insert(0, "Geral")
                    return {"folders": folders, "order": data.get("order") or []}
            except (OSError, json.JSONDecodeError):
                pass
        meta = {"folders": ["Geral"], "order": []}
        self.save_meta(meta)
        return meta

    def save_meta(self, meta: dict[str, Any]) -> None:
        self.meta_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def list_folders(self) -> list[str]:
        return list(self.load_meta()["folders"])

    def add_folder(self, name: str) -> list[str]:
        clean = (name or "").strip()
        meta = self.load_meta()
        if clean and clean not in meta["folders"]:
            meta["folders"].append(clean)
            self.save_meta(meta)
        return list(meta["folders"])

    def list_conversations(self) -> list[Conversation]:
        items: list[Conversation] = []
        for p in sorted(self.data_dir.glob("conv_*.json")):
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and "id" in raw:
                    items.append(Conversation.from_dict(raw))
            except (OSError, json.JSONDecodeError):
                continue
        items.sort(key=lambda c: c.updated_at or "", reverse=True)
        return items

    def get(self, conv_id: str) -> Conversation | None:
        p = self.data_dir / f"{conv_id}.json"
        if not p.exists():
            return None
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return Conversation.from_dict(raw)
        except (OSError, json.JSONDecodeError):
            return None
        return None

    def save(self, conv: Conversation) -> Conversation:
        conv.updated_at = utc_now_iso()
        p = self.data_dir / f"{conv.id}.json"
        p.write_text(
            json.dumps(conv.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return conv

    def delete(self, conv_id: str) -> bool:
        p = self.data_dir / f"{conv_id}.json"
        if p.exists():
            try:
                p.unlink()
                return True
            except OSError:
                return False
        return False
