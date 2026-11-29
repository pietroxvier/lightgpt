#!/usr/bin/env python3
"""Visual analysis CLI for non-vision / text-only agents via the LightGPT proxy.

Uses OpenAI Responses API (`POST /v1/responses`) with `previous_response_id` so
`vision_thread.json` stays < 1 KB (zero base64 stored on disk) while preserving
the exact server-side ChatGPT conversation across turns.

Zero external dependencies (Python 3.10+ standard library only).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_API_URL = os.environ.get("LIGHTGPT_API_URL", "http://127.0.0.1:4035")
DEFAULT_MAX_IMAGES_PER_TURN = 4
HARD_MAX_IMAGES_PER_TURN = 10
TRANSIENT_HTTP_CODES = {500, 502, 503, 504}

PROFILES: dict[str, tuple[str, str]] = {
    "fast": ("gpt-6-2-instant", "none"),
    "balanced": ("gpt-6-2-thinking", "standard"),
    "deep": ("gpt-6-2-thinking", "high"),
}

DEFAULT_SYSTEM_PROMPT = (
    "You are a precise visual-analysis assistant for a text-only coding/task agent. "
    "Describe every relevant visual detail accurately in structured text: exact visible "
    "text/labels/errors (verbatim), layout & spatial relationships, colors/contrast, "
    "UI states, clipping/overlaps, and anomalies. Never guess unreadable text—mark it "
    "as [unreadable]. Reference attached images by their [Image k: filename] label, "
    "and remember prior images in this thread for comparisons."
)


def _resolve_profile(profile: str, model_arg: str, reasoning_arg: str) -> tuple[str, str]:
    prof_model, prof_reasoning = PROFILES[profile]
    resolved_model = model_arg or prof_model
    if reasoning_arg:
        resolved_reasoning = reasoning_arg
    elif model_arg and not resolved_model.endswith("-thinking"):
        resolved_reasoning = "none"
    else:
        resolved_reasoning = prof_reasoning

    if resolved_reasoning == "auto":
        resolved_reasoning = "high" if resolved_model.endswith("-thinking") else "none"
    return resolved_model, resolved_reasoning


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 180.0,
    api_key: str = "",
    account: str = "",
) -> tuple[int, Any]:
    headers = {"Accept": "application/json"}
    data: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if account:
        headers["x-chatgpt-account"] = account

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"raw": raw[:400]}
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, {"error": str(exc)}


def _jpeg_dimensions(data: bytes) -> tuple[int | None, int | None]:
    idx = 2
    size = len(data)
    while idx + 9 < size:
        if data[idx] != 0xFF:
            idx += 1
            continue
        marker = data[idx + 1]
        if marker in {0xC0, 0xC1, 0xC2}:
            h, w = struct.unpack(">HH", data[idx + 5 : idx + 9])
            return w, h
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            idx += 2
            continue
        if idx + 4 >= size:
            break
        seg_len = struct.unpack(">H", data[idx + 2 : idx + 4])[0]
        if seg_len < 2:
            break
        idx += 2 + seg_len
    return None, None


def _webp_dimensions(data: bytes) -> tuple[int | None, int | None]:
    if len(data) < 30:
        return None, None
    chunk = data[12:16]
    if chunk == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8 " and len(data) >= 30:
        w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        return w, h
    if chunk == b"VP8L" and len(data) >= 25:
        bits = struct.unpack("<I", data[21:25])[0]
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return w, h
    return None, None


def _inspect_image_bytes(data: bytes) -> tuple[str, int | None, int | None]:
    """Validate image magic bytes and extract (mime, width, height)."""
    if len(data) < 16:
        raise ValueError("File is too small to be a valid image")
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return "image/png", w, h
    if data[:2] == b"\xff\xd8":
        w, h = _jpeg_dimensions(data)
        return "image/jpeg", w, h
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        w, h = _webp_dimensions(data)
        return "image/webp", w, h
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        w, h = struct.unpack("<HH", data[6:10])
        return "image/gif", w, h
    raise ValueError("Bytes do not match PNG/JPEG/WEBP/GIF header")


def _prepare_image(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    data = path.read_bytes()
    try:
        mime, w, h = _inspect_image_bytes(data)
    except ValueError as exc:
        raise ValueError(f"Invalid or corrupt image file: {path} ({exc})") from exc
    b64 = base64.b64encode(data).decode("ascii")
    return {
        "filename": path.name,
        "path": str(path.resolve()),
        "width": w,
        "height": h,
        "data_url": f"data:{mime};base64,{b64}",
    }


def _load_thread_state(thread_path: Path | None) -> dict[str, Any]:
    empty = {
        "exists": False,
        "is_legacy_v1": False,
        "last_response_id": "",
        "conversation_id": "",
        "turns_in_thread": 0,
        "system_prompt": "",
        "messages": [],
    }
    if thread_path is None or not thread_path.is_file():
        return empty
    try:
        raw = json.loads(thread_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty
    if not isinstance(raw, dict):
        return empty
    is_legacy = bool("messages" in raw and not raw.get("last_response_id"))
    msgs = raw.get("messages") if isinstance(raw.get("messages"), list) else []
    legacy_sys = ""
    if is_legacy and msgs and isinstance(msgs[0], dict) and msgs[0].get("role") == "system":
        legacy_sys = str(msgs[0].get("content") or "")
    return {
        "exists": True,
        "is_legacy_v1": is_legacy,
        "last_response_id": str(raw.get("last_response_id") or ""),
        "conversation_id": str(raw.get("conversation_id") or ""),
        "turns_in_thread": int(raw.get("turns_in_thread") or 0),
        "system_prompt": str(raw.get("system_prompt") or legacy_sys),
        "messages": list(msgs),
    }


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _save_thread_state_v2(
    thread_path: Path,
    *,
    last_response_id: str,
    conversation_id: str,
    turns_in_thread: int,
    system_prompt: str,
    profile: str,
    model: str,
    reasoning_effort: str,
) -> None:
    _atomic_write_json(
        thread_path,
        {
            "schema_version": 2,
            "last_response_id": last_response_id,
            "conversation_id": conversation_id,
            "turns_in_thread": turns_in_thread,
            "system_prompt": system_prompt,
            "profile": profile,
            "model": model,
            "reasoning_effort": reasoning_effort,
            "updated_at": time.time(),
        },
    )


def _extract_responses_text(resp_body: Any) -> str:
    if not isinstance(resp_body, dict):
        return ""
    output = resp_body.get("output")
    if not isinstance(output, list):
        return ""
    parts_acc: list[str] = []
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") == "output_text":
                txt = part.get("text")
                if isinstance(txt, str) and txt:
                    parts_acc.append(txt)
    return "".join(parts_acc)


def _send_responses_turn(
    base_url: str,
    *,
    content_parts: list[dict[str, Any]],
    instructions: str,
    previous_response_id: str,
    model: str,
    reasoning: str,
    timeout: float,
    retries: int,
    api_key: str,
    account: str,
) -> tuple[int, Any, str, str, str]:
    payload: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "stream": False,
        "input": [
            {
                "type": "message",
                "role": "user",
                "content": content_parts,
            }
        ],
    }
    if previous_response_id:
        payload["previous_response_id"] = previous_response_id
    if reasoning and reasoning != "none":
        payload["reasoning_effort"] = reasoning

    status = 0
    resp_body: Any = {}
    attempts = max(1, retries + 1)
    for attempt in range(1, attempts + 1):
        status, resp_body = _http_json(
            f"{base_url}/v1/responses",
            method="POST",
            payload=payload,
            timeout=timeout,
            api_key=api_key,
            account=account,
        )
        if status in {200, 400, 429}:
            break
        if status in TRANSIENT_HTTP_CODES or status == 0:
            if attempt < attempts:
                time.sleep(min(2**attempt, 10))
                continue
        break

    if status != 200 or not isinstance(resp_body, dict):
        return status, resp_body, "", "", ""

    text = _extract_responses_text(resp_body)
    resp_id = str(resp_body.get("id") or "")
    meta = resp_body.get("metadata")
    conv_id = str(meta.get("conversation_id") or "") if isinstance(meta, dict) else ""
    return status, resp_body, text, resp_id, conv_id


def _run_legacy_v1_followup(
    args: argparse.Namespace,
    *,
    prompt: str,
    state: dict[str, Any],
    model: str,
    reasoning: str,
    thread_path: Path | None,
) -> int:
    base = args.api_url.rstrip("/")
    messages = list(state["messages"])
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
    if reasoning and reasoning != "none":
        payload["reasoning_effort"] = reasoning

    status, resp_body = _http_json(
        f"{base}/v1/chat/completions",
        method="POST",
        payload=payload,
        timeout=args.timeout,
        api_key=args.api_key,
        account=args.account,
    )
    if status != 200 or not isinstance(resp_body, dict):
        print(json.dumps({"ok": False, "http_status": status, "error": resp_body}, ensure_ascii=False, indent=2))
        return 1

    choices = resp_body.get("choices") or []
    reply = ""
    if choices and isinstance(choices[0], dict):
        reply = str((choices[0].get("message") or {}).get("content") or "")
    messages.append({"role": "assistant", "content": reply})

    cleanup_result: Any = None
    if args.cleanup:
        _, cleanup_result = _http_json(
            f"{base}/v1/conversations/delete-by-messages",
            method="POST",
            payload={"messages": messages},
            timeout=30.0,
            api_key=args.api_key,
        )
    elif thread_path is not None:
        _atomic_write_json(
            thread_path,
            {
                "model": model,
                "reasoning_effort": reasoning,
                "updated_at": time.time(),
                "messages": messages,
            },
        )

    turns = sum(1 for m in messages if isinstance(m, dict) and m.get("role") == "user")
    print(
        json.dumps(
            {
                "ok": True,
                "profile": args.profile,
                "model_used": resp_body.get("model", model),
                "reasoning_effort": None if reasoning == "none" else reasoning,
                "images_sent": [],
                "batches": 1,
                "max_images_per_turn": max(1, min(int(args.max_images_per_turn), HARD_MAX_IMAGES_PER_TURN)),
                "thread_file": str(thread_path.resolve()) if (thread_path and not args.cleanup) else None,
                "turns_in_thread": turns,
                "response_id": None,
                "conversation_id": None,
                "thread_reset": False,
                "description": reply,
                "cleanup": cleanup_result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _chunk_list(items: list[dict[str, Any]], chunk_size: int) -> list[list[dict[str, Any]]]:
    return [items[i : i + chunk_size] for i in range(0, len(items), chunk_size)]


def _cmd_analyze(args: argparse.Namespace) -> int:
    try:
        prompt = args.prompt
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
        if not prompt:
            print(json.dumps({"ok": False, "error": "Empty analysis prompt"}))
            return 2

        image_paths = [Path(p) for p in (args.image or [])]
        if not image_paths and not args.thread:
            print(json.dumps({"ok": False, "error": "Provide at least one --image or an existing --thread"}))
            return 2

        prepared_images = [_prepare_image(p) for p in image_paths]
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2

    resolved_model, resolved_reasoning = _resolve_profile(args.profile, args.model, args.reasoning)
    per_turn = max(1, min(int(args.max_images_per_turn), HARD_MAX_IMAGES_PER_TURN))
    thread_path = Path(args.thread) if args.thread else None
    state = _load_thread_state(thread_path)

    if state["is_legacy_v1"] and not prepared_images:
        return _run_legacy_v1_followup(
            args,
            prompt=prompt,
            state=state,
            model=resolved_model,
            reasoning=resolved_reasoning,
            thread_path=thread_path,
        )

    sys_prompt = (args.system or state["system_prompt"] or DEFAULT_SYSTEM_PROMPT).strip()
    prev_resp_id = "" if state["is_legacy_v1"] else state["last_response_id"]
    conv_id = "" if state["is_legacy_v1"] else state["conversation_id"]
    turns_count = 0 if state["is_legacy_v1"] else state["turns_in_thread"]
    thread_reset = False

    if not prepared_images and not prev_resp_id:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "Thread state does not exist or has no previous_response_id; pass --image",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    base = args.api_url.rstrip("/")
    batches = _chunk_list(prepared_images, per_turn) if prepared_images else [[]]
    total_batches = len(batches)
    global_idx = 0
    last_reply = ""
    last_body: Any = {}

    for idx, batch in enumerate(batches, start=1):
        if total_batches > 1 and idx < total_batches:
            turn_text = (
                f"[Batch {idx}/{total_batches} — Observation Only]\n"
                f"Record concise, factual bullet-point notes for each labeled image in this batch "
                f"relevant to the goal below. Do NOT produce the final synthesis yet; "
                f"remaining images follow in the next batch.\n\nGoal: {prompt}"
            )
        elif total_batches > 1:
            turn_text = (
                f"[Batch {idx}/{total_batches} — Final Synthesis]\n"
                f"Combine your observations from all {len(prepared_images)} images across "
                f"Batches 1..{total_batches} (referencing them by [Image k: filename]) "
                f"and answer thoroughly:\n\n{prompt}"
            )
        else:
            turn_text = prompt

        content_parts: list[dict[str, Any]] = [{"type": "input_text", "text": turn_text}]
        for img in batch:
            global_idx += 1
            dim_suffix = (
                f" ({img['width']}x{img['height']})"
                if img["width"] and img["height"]
                else ""
            )
            content_parts.append(
                {
                    "type": "input_text",
                    "text": f"\n[Image {global_idx}: {img['filename']}{dim_suffix}]",
                }
            )
            content_parts.append(
                {
                    "type": "input_image",
                    "image_url": img["data_url"],
                }
            )

        status, resp_body, reply, new_resp_id, new_conv_id = _send_responses_turn(
            base,
            content_parts=content_parts,
            instructions=sys_prompt,
            previous_response_id=prev_resp_id,
            model=resolved_model,
            reasoning=resolved_reasoning,
            timeout=args.timeout,
            retries=args.retries,
            api_key=args.api_key,
            account=args.account,
        )

        if (
            status == 400
            and prev_resp_id
            and "previous_response_id" in json.dumps(resp_body)
            and len(prepared_images) > 0
            and idx == 1
        ):
            thread_reset = True
            prev_resp_id = ""
            conv_id = ""
            turns_count = 0
            status, resp_body, reply, new_resp_id, new_conv_id = _send_responses_turn(
                base,
                content_parts=content_parts,
                instructions=sys_prompt,
                previous_response_id="",
                model=resolved_model,
                reasoning=resolved_reasoning,
                timeout=args.timeout,
                retries=args.retries,
                api_key=args.api_key,
                account=args.account,
            )

        if status != 200:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "http_status": status,
                        "batch": idx,
                        "total_batches": total_batches,
                        "error": resp_body,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1

        prev_resp_id = new_resp_id or prev_resp_id
        conv_id = new_conv_id or conv_id
        turns_count += 1
        last_reply = reply
        last_body = resp_body

        if thread_path is not None and not args.cleanup:
            _save_thread_state_v2(
                thread_path,
                last_response_id=prev_resp_id,
                conversation_id=conv_id,
                turns_in_thread=turns_count,
                system_prompt=sys_prompt,
                profile=args.profile,
                model=resolved_model,
                reasoning_effort=resolved_reasoning,
            )

    cleanup_result: Any = None
    if args.cleanup:
        target_id = conv_id or prev_resp_id
        if target_id:
            _, cleanup_result = _http_json(
                f"{base}/v1/conversations/{target_id}",
                method="DELETE",
                timeout=30.0,
                api_key=args.api_key,
            )

    out = {
        "ok": True,
        "profile": args.profile,
        "model_used": last_body.get("model", resolved_model) if isinstance(last_body, dict) else resolved_model,
        "reasoning_effort": None if resolved_reasoning == "none" else resolved_reasoning,
        "images_sent": [img["path"] for img in prepared_images],
        "batches": total_batches,
        "max_images_per_turn": per_turn,
        "thread_file": str(thread_path.resolve()) if (thread_path and not args.cleanup) else None,
        "turns_in_thread": turns_count,
        "response_id": prev_resp_id or None,
        "conversation_id": conv_id or None,
        "thread_reset": thread_reset,
        "description": last_reply,
        "cleanup": cleanup_result,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def _cmd_delete_thread(args: argparse.Namespace) -> int:
    base = args.api_url.rstrip("/")
    tpath = Path(args.thread)
    state = _load_thread_state(tpath)
    if not state["exists"]:
        print(json.dumps({"deleted": False, "error": "empty or missing thread file"}))
        return 1

    target_id = state["conversation_id"] or state["last_response_id"]
    if target_id:
        code, body = _http_json(
            f"{base}/v1/conversations/{target_id}",
            method="DELETE",
            timeout=30.0,
            api_key=args.api_key,
        )
    elif state["messages"]:
        code, body = _http_json(
            f"{base}/v1/conversations/delete-by-messages",
            method="POST",
            payload={"messages": state["messages"]},
            timeout=30.0,
            api_key=args.api_key,
        )
    else:
        print(json.dumps({"deleted": False, "error": "thread file contains no id or messages"}))
        return 1

    if code in {200, 404} and args.remove_state_file and tpath.is_file():
        tpath.unlink()
    print(json.dumps({"http_status": code, "result": body}, ensure_ascii=False, indent=2))
    return 0 if code in {200, 404} else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze images and screenshots in text for non-vision agents via LightGPT."
    )
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="LightGPT proxy base URL (env LIGHTGPT_API_URL; default local proxy)")
    parser.add_argument(
        "--api-key",
        default=os.environ.get("LIGHTGPT_API_KEY", ""),
        help="Optional Bearer API key (env LIGHTGPT_API_KEY)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    an = sub.add_parser("analyze", help="Analyze one or more images (preserving thread continuity)")
    an.add_argument(
        "--profile",
        default="balanced",
        choices=["fast", "balanced", "deep"],
        help="Speed/depth preset: fast (gpt-6-2-instant), balanced (default: gpt-6-2-thinking + standard), deep (gpt-6-2-thinking + high)",
    )
    an.add_argument(
        "--image",
        action="append",
        default=[],
        help="Path to an image/screenshot to analyze (repeatable for multiple images)",
    )
    an.add_argument("--prompt", default="", help="What the visual agent should inspect/describe")
    an.add_argument("--prompt-file", default="", help="Read prompt from a UTF-8 file")
    an.add_argument("--system", default="", help="Optional custom system prompt")
    an.add_argument(
        "--model",
        default="",
        help="Explicit model override (overrides --profile model)",
    )
    an.add_argument(
        "--reasoning",
        default="",
        choices=["", "auto", "none", "standard", "extended", "low", "medium", "high"],
        help="Explicit reasoning override (overrides --profile reasoning)",
    )
    an.add_argument(
        "--max-images-per-turn",
        type=int,
        default=DEFAULT_MAX_IMAGES_PER_TURN,
        help="Max images per ChatGPT turn before auto-chunking within the same thread (default: 4, max: 10)",
    )
    an.add_argument(
        "--thread",
        default="",
        help="Path to lightweight JSON thread state (< 1 KB) so all analyses stay in ONE ChatGPT chat",
    )
    an.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete the ChatGPT thread immediately after this one-off analysis",
    )
    an.add_argument("--account", default="", help="Optional x-chatgpt-account email pin")
    an.add_argument("--timeout", type=float, default=180.0, help="HTTP timeout in seconds")
    an.add_argument("--retries", type=int, default=2, help="Retries on transient 5xx/network errors")

    dt = sub.add_parser("delete-thread", help="Delete a vision thread remotely and locally")
    dt.add_argument("--thread", required=True, help="Path to the thread JSON state file")
    dt.add_argument(
        "--remove-state-file",
        action="store_true",
        help="Also delete the local thread JSON file after remote deletion",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "analyze":
        return _cmd_analyze(args)
    if args.command == "delete-thread":
        return _cmd_delete_thread(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
