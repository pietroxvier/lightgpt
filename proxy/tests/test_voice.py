"""Unit tests for voice slug normalization and Lilita blueprint instructions."""

from __future__ import annotations

import json

from app.voice import (
    DEFAULT_LILITA_INSTRUCTIONS,
    MAX_VOICE_INSTRUCTIONS_CHARS,
    REGIONAL_REALTIME_VOICES,
    _build_session_json,
    normalize_voice,
    sanitize_instructions,
)


def test_normalize_voice_global_and_aliases() -> None:
    assert normalize_voice("cove") == "cove"
    assert normalize_voice("EMBER") == "ember"
    assert normalize_voice("arbor") == "fathom"
    assert normalize_voice("sol") == "glimmer"
    assert normalize_voice("spruce") == "orbit"


def test_normalize_voice_regional_argentine_and_mexican() -> None:
    for slug in ("calandria", "compas", "hornero", "luciernaga", "destello"):
        assert slug in REGIONAL_REALTIME_VOICES
        assert normalize_voice(slug) == slug
    assert normalize_voice("Compás") == "compas"
    assert normalize_voice("Luciérnaga") == "luciernaga"


def test_normalize_voice_passthrough_and_safe_fallback() -> None:
    assert normalize_voice("future_voice-01") == "future_voice-01"
    assert normalize_voice("") == "cove"
    assert normalize_voice("   ") == "cove"
    assert normalize_voice("a") == "cove"
    assert normalize_voice("bad voice!") == "cove"
    assert normalize_voice("../etc/passwd") == "cove"
    assert normalize_voice("x" * 60) == "cove"


def test_sanitize_instructions_and_session_json() -> None:
    assert sanitize_instructions(None) == ""
    assert sanitize_instructions("   ") == ""
    long_text = "a" * (MAX_VOICE_INSTRUCTIONS_CHARS + 500)
    assert len(sanitize_instructions(long_text)) == MAX_VOICE_INSTRUCTIONS_CHARS

    raw_no_instr = json.loads(_build_session_json("calandria", "wingman", "es"))
    assert raw_no_instr["voice"] == "calandria"
    assert raw_no_instr["language_code"] == "es"
    assert "instructions" not in raw_no_instr

    raw_with_instr = json.loads(
        _build_session_json("hornero", "wingman", "es", "  Sou Lilita.  "),
    )
    assert raw_with_instr["voice"] == "hornero"
    assert raw_with_instr["instructions"] == "Sou Lilita."


def test_default_lilita_blueprint_has_required_blocks() -> None:
    for block in (
        "[Identidade]",
        "[Voz, Sotaque e Ritmo]",
        "[Regras de Fala]",
        "[Áudio e Ruído]",
    ):
        assert block in DEFAULT_LILITA_INSTRUCTIONS
