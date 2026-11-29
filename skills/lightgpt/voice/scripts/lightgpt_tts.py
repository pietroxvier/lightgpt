#!/usr/bin/env python3
"""CLI helper for generating voice narrations (TTS) via the LightGPT proxy.

Uses only the Python standard library (Python 3.10+). Supports:
- Health & voice catalog inspection (`health`, `voices`)
- High-craft neural TTS narration via `POST /v1/audio/speech` (`speak`)
- Audio magic-byte validation for MP3 and AAC outputs
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_API_URL = os.environ.get("LIGHTGPT_API_URL", "http://127.0.0.1:4035")


def _http_raw(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 120.0,
    api_key: str = "",
) -> tuple[int, bytes, str]:
    headers = {"Accept": "*/*"}
    data: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = str(resp.headers.get("content-type") or "")
            return resp.status, resp.read(), ctype
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), str(exc.headers.get("content-type") or "")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, json.dumps({"error": str(exc)}).encode("utf-8"), "application/json"


def _validate_audio_bytes(data: bytes, fmt: str) -> None:
    if len(data) < 32:
        raise ValueError("Audio response is too small to be valid")
    head = data[:4]
    if fmt == "mp3":
        if head[:3] == b"ID3" or (head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
            return
    elif fmt == "aac":
        if head[0] == 0xFF and (head[1] & 0xF0) == 0xF0:
            return
    raise ValueError(f"Unexpected {fmt.upper()} header bytes: {head.hex()}")


def _cmd_voices(args: argparse.Namespace) -> int:
    base = args.api_url.rstrip("/")
    code, raw, _ = _http_raw(f"{base}/api/voice/voices", timeout=15.0, api_key=args.api_key)
    try:
        body = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        body = {"raw": raw[:300].decode("utf-8", errors="replace")}
    print(json.dumps({"http_status": code, "result": body}, ensure_ascii=False, indent=2))
    return 0 if code == 200 else 1


def _cmd_speak(args: argparse.Namespace) -> int:
    text = args.text
    if args.text_file:
        text = Path(args.text_file).read_text(encoding="utf-8").strip()
    if not text or not text.strip():
        print(json.dumps({"ok": False, "error": "Empty narration text"}))
        return 2

    fmt = args.format.lower()
    base = args.api_url.rstrip("/")
    payload = {
        "input": text.strip(),
        "voice": args.voice,
        "response_format": fmt,
        "model": args.model,
        "cleanup": not args.keep_thread,
    }
    code, raw, ctype = _http_raw(
        f"{base}/v1/audio/speech",
        method="POST",
        payload=payload,
        timeout=args.timeout,
        api_key=args.api_key,
    )
    if code != 200:
        try:
            err = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            err = {"raw": raw[:400].decode("utf-8", errors="replace")}
        print(json.dumps({"ok": False, "http_status": code, "error": err}, ensure_ascii=False, indent=2))
        return 1

    _validate_audio_bytes(raw, fmt)
    out_path = Path(args.out)
    if out_path.suffix.lower() not in {".mp3", ".aac"}:
        out_path = out_path.with_suffix(f".{fmt}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw)

    print(
        json.dumps(
            {
                "ok": True,
                "path": str(out_path.resolve()),
                "voice": args.voice,
                "format": fmt,
                "content_type": ctype,
                "bytes": len(raw),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate neural voice narrations (TTS) via the local LightGPT proxy."
    )
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="LightGPT proxy base URL (env LIGHTGPT_API_URL; default local proxy)")
    parser.add_argument(
        "--api-key",
        default=os.environ.get("LIGHTGPT_API_KEY", ""),
        help="Optional Bearer API key (env LIGHTGPT_API_KEY)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("voices", help="List available ChatGPT neural voices from the active account")

    sp = sub.add_parser("speak", help="Synthesize text narration to an MP3 or AAC audio file")
    sp.add_argument("--text", default="", help="Text to narrate")
    sp.add_argument("--text-file", default="", help="Read narration text from a UTF-8 file")
    sp.add_argument("--voice", default="maple", help="Voice slug (maple, vale, breeze, glimmer/sol, juniper, ember, cove, orbit/spruce, fathom/arbor)")
    sp.add_argument("--format", default="mp3", choices=["mp3", "aac"], help="Output audio format (default: mp3)")
    sp.add_argument("--model", default="gpt-5-6-instant", help="ChatGPT model used to echo text before synthesis")
    sp.add_argument("--out", required=True, help="Output .mp3 or .aac path")
    sp.add_argument("--keep-thread", action="store_true", help="Keep the temporary ChatGPT thread instead of deleting it")
    sp.add_argument("--timeout", type=float, default=120.0, help="HTTP timeout in seconds")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "voices":
        return _cmd_voices(args)
    if args.command == "speak":
        return _cmd_speak(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
