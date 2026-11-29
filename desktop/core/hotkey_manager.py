"""Hotkey manager helper for LightGPT Desktop."""
from __future__ import annotations

from collections.abc import Callable


class HotkeyManager:
    def __init__(self) -> None:
        self._callbacks: dict[str, Callable[[], None]] = {}

    def register(self, shortcut: str, callback: Callable[[], None]) -> None:
        self._callbacks[shortcut] = callback

    def trigger(self, shortcut: str) -> bool:
        cb = self._callbacks.get(shortcut)
        if cb:
            cb()
            return True
        return False
