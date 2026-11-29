"""Live bridge helper for external LightGPT status notifications."""
from __future__ import annotations

from typing import Any


def get_bridge_status(provider) -> dict[str, Any]:
    return provider.health()
