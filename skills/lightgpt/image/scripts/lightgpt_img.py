#!/usr/bin/env python3
"""CLI helper for generating, editing, and managing images via the LightGPT proxy.

Uses only the Python standard library (Python 3.10+). Supports:
- Health & account status checks (`health`)
- Single-shot and multi-turn image generation/editing (`generate`)
- Local reference image uploads via base64 data URLs (`--ref`)
- ChatGPT-only model selection (`--model`) and reasoning effort (`--reasoning`)
- Persistent thread state (`--thread`) for iterative visual refinement
- Automatic server-side + local thread cleanup (`--cleanup` or `delete-thread`)
- Magic-byte and dimension validation of downloaded image files
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import mimetypes
import re
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_API_URL = os.environ.get("LIGHTGPT_API_URL", "http://127.0.0.1:4035")
IMAGE_MD_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")
RAW_URL_RE = re.compile(
    r"https?://[^\s<>\"')\]]+\.(?:png|jpe?g|webp|gif)(?:\?[^\s<>\"')\]]*)?",
    re.IGNORECASE,
)
TRANSIENT_HTTP_CODES = {500, 502, 503, 504}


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


def _encode_image_data_url(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Reference image not found: {path}")
    mime, _ = mimetypes.guess_type(path.name)
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _extract_image_urls(text: str) -> list[str]:
    urls: list[str] = []
    for match in IMAGE_MD_RE.findall(text):
        clean = match.strip().strip("<>")
        if clean and clean not in urls:
            urls.append(clean)
    if not urls:
        for match in RAW_URL_RE.findall(text):
            if match not in urls:
                urls.append(match)
    return urls


def _inspect_image_bytes(data: bytes) -> tuple[str, int | None, int | None, int | None]:
    """Validate image magic bytes and extract (ext, width, height, frames)."""
    if len(data) < 16:
        raise ValueError("Downloaded file is too small to be a valid image")
    # PNG
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return ".png", w, h, 1
    # JPEG
    if data[:2] == b"\xff\xd8":
        w, h = _jpeg_dimensions(data)
        return ".jpg", w, h, 1
    # WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        w, h = _webp_dimensions(data)
        return ".webp", w, h, 1
    # GIF
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        w, h = struct.unpack("<HH", data[6:10])
        frames = _count_gif_frames(data)
        return ".gif", w, h, frames
    raise ValueError("Downloaded bytes do not match PNG/JPEG/WEBP/GIF header")


def _count_gif_frames(data: bytes) -> int:
    """Count image descriptor blocks in a GIF87a/GIF89a byte stream (stdlib-only)."""
    if len(data) < 13:
        return 0
    pos = 13
    packed = data[10]
    if packed & 0x80:
        gct_size = 3 * (1 << ((packed & 0x07) + 1))
        pos += gct_size

    frames = 0
    size = len(data)
    while pos < size:
        block = data[pos]
        if block == 0x3B:  # Trailer
            break
        if block == 0x21:  # Extension block
            pos += 2
            while pos < size:
                sub_len = data[pos]
                pos += 1
                if sub_len == 0:
                    break
                pos += sub_len
        elif block == 0x2C:  # Image Descriptor
            frames += 1
            if pos + 10 > size:
                break
            img_packed = data[pos + 9]
            pos += 10
            if img_packed & 0x80:
                lct_size = 3 * (1 << ((img_packed & 0x07) + 1))
                pos += lct_size
            pos += 1  # LZW minimum code size
            while pos < size:
                sub_len = data[pos]
                pos += 1
                if sub_len == 0:
                    break
                pos += sub_len
        else:
            break
    return frames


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


def _download_image(
    url: str,
    dest_path: Path,
    *,
    api_url: str,
    timeout: float = 60.0,
) -> dict[str, Any]:
    resolved_url = url
    if url.startswith("/"):
        resolved_url = api_url.rstrip("/") + url
    req = urllib.request.Request(
        resolved_url,
        headers={"User-Agent": "lightgpt-image-gen/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    ext, width, height, frames = _inspect_image_bytes(data)

    final_path = dest_path
    if final_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        final_path = final_path.with_suffix(ext)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    final_path.write_bytes(data)
    return {
        "path": str(final_path.resolve()),
        "bytes": len(data),
        "width": width,
        "height": height,
        "frames": frames,
        "source_url": resolved_url,
    }


def _load_thread_messages(thread_path: Path | None) -> list[dict[str, Any]]:
    if thread_path is None or not thread_path.is_file():
        return []
    raw = json.loads(thread_path.read_text(encoding="utf-8"))
    msgs = raw.get("messages") if isinstance(raw, dict) else None
    return list(msgs) if isinstance(msgs, list) else []


def _save_thread_state(
    thread_path: Path,
    messages: list[dict[str, Any]],
    *,
    model: str,
    reasoning: str,
) -> None:
    thread_path.parent.mkdir(parents=True, exist_ok=True)
    state = {
        "model": model,
        "reasoning_effort": reasoning,
        "updated_at": time.time(),
        "messages": messages,
    }
    thread_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _cmd_health(args: argparse.Namespace) -> int:
    base = args.api_url.rstrip("/")
    code_h, health = _http_json(f"{base}/healthz", timeout=5.0)
    code_a, accts = _http_json(
        f"{base}/v1/accounts", timeout=5.0, api_key=args.api_key
    )
    code_m, models = _http_json(
        f"{base}/v1/models", timeout=5.0, api_key=args.api_key
    )
    ok = code_h == 200 and code_a == 200
    out = {
        "ok": ok,
        "api_url": base,
        "healthz": health if code_h == 200 else {"http_status": code_h, "detail": health},
        "accounts": accts.get("accounts", []) if isinstance(accts, dict) else [],
        "models": [
            m.get("id")
            for m in (models.get("data", []) if isinstance(models, dict) else [])
            if isinstance(m, dict)
        ],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def _cmd_list_threads(args: argparse.Namespace) -> int:
    base = args.api_url.rstrip("/")
    code, body = _http_json(
        f"{base}/v1/conversations?limit={args.limit}",
        timeout=10.0,
        api_key=args.api_key,
    )
    print(json.dumps({"http_status": code, "result": body}, ensure_ascii=False, indent=2))
    return 0 if code == 200 else 1


def _cmd_slice_gif(args: argparse.Namespace) -> int:
    try:
        from PIL import Image
    except ImportError:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": (
                        "Pillow (PIL) is required for slice-gif. Run with the LightGPT venv: "
                        r'C:\Users\Acer VX 15\chatgpt-account-export-extension\chatgpt.com-to-openai-api\.venv\Scripts\python.exe'
                    ),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    sheet_path = Path(args.sheet)
    if not sheet_path.is_file():
        print(json.dumps({"ok": False, "error": f"Sprite sheet not found: {sheet_path}"}))
        return 2

    img = Image.open(sheet_path).convert("RGBA")
    cols = max(1, int(args.cols))
    rows = max(1, int(args.rows))
    trim = max(0, int(args.trim_px))
    cell_w = img.width // cols
    cell_h = img.height // rows

    frames: list[Any] = []
    for r in range(rows):
        for c in range(cols):
            left = c * cell_w + trim
            top = r * cell_h + trim
            right = (c + 1) * cell_w - trim
            bottom = (r + 1) * cell_h - trim
            if right <= left or bottom <= top:
                continue
            cell = img.crop((left, top, right, bottom)).convert("P", palette=Image.Palette.ADAPTIVE)
            frames.append(cell)

    if args.pingpong and len(frames) > 2:
        frames = frames + list(reversed(frames[1:-1]))

    if not frames:
        print(json.dumps({"ok": False, "error": "No frames extracted from sprite sheet"}))
        return 1

    out_path = Path(args.out)
    if out_path.suffix.lower() != ".gif":
        out_path = out_path.with_suffix(".gif")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration_ms = max(20, int(round(1000.0 / max(0.5, float(args.fps)))))
    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=duration_ms,
        loop=0,
        optimize=True,
        disposal=2,
    )
    print(
        json.dumps(
            {
                "ok": True,
                "path": str(out_path.resolve()),
                "frames": len(frames),
                "width": frames[0].width,
                "height": frames[0].height,
                "duration_ms": duration_ms,
                "bytes": out_path.stat().st_size,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_delete_thread(args: argparse.Namespace) -> int:
    base = args.api_url.rstrip("/")
    if args.id:
        code, body = _http_json(
            f"{base}/v1/conversations/{args.id}",
            method="DELETE",
            timeout=30.0,
            api_key=args.api_key,
        )
        print(json.dumps({"http_status": code, "result": body}, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if args.thread:
        tpath = Path(args.thread)
        msgs = _load_thread_messages(tpath)
        if not msgs:
            print(json.dumps({"deleted": False, "error": "empty or missing thread file"}))
            return 1
        code, body = _http_json(
            f"{base}/v1/conversations/delete-by-messages",
            method="POST",
            payload={"messages": msgs},
            timeout=30.0,
            api_key=args.api_key,
        )
        if code == 200 and args.remove_state_file and tpath.is_file():
            tpath.unlink()
        print(json.dumps({"http_status": code, "result": body}, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    print(json.dumps({"error": "Provide --id or --thread"}))
    return 2


def _cmd_generate(args: argparse.Namespace) -> int:
    base = args.api_url.rstrip("/")
    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt:
        print(json.dumps({"ok": False, "error": "Empty prompt"}))
        return 2

    thread_path = Path(args.thread) if args.thread else None
    messages = _load_thread_messages(thread_path)
    if args.system and not any(m.get("role") == "system" for m in messages):
        messages.insert(0, {"role": "system", "content": args.system})

    if args.ref:
        parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for ref_str in args.ref:
            data_url = _encode_image_data_url(Path(ref_str))
            parts.append({"type": "image_url", "image_url": {"url": data_url}})
        user_msg: dict[str, Any] = {"role": "user", "content": parts}
    else:
        user_msg = {"role": "user", "content": prompt}

    messages.append(user_msg)

    effective_reasoning = args.reasoning
    if effective_reasoning == "auto":
        effective_reasoning = "high" if args.model.endswith("-thinking") else ""
    elif effective_reasoning == "none":
        effective_reasoning = ""

    payload: dict[str, Any] = {
        "model": args.model,
        "messages": messages,
        "stream": False,
    }
    if effective_reasoning:
        payload["reasoning_effort"] = effective_reasoning

    status = 0
    resp_body: Any = {}
    attempts = max(1, args.retries + 1)
    for attempt in range(1, attempts + 1):
        status, resp_body = _http_json(
            f"{base}/v1/chat/completions",
            method="POST",
            payload=payload,
            timeout=args.timeout,
            api_key=args.api_key,
            account=args.account,
        )
        if status == 200:
            break
        if status == 429:
            break  # Do not hammer rate-limited accounts
        if status in TRANSIENT_HTTP_CODES or status == 0:
            if attempt < attempts:
                time.sleep(min(2**attempt, 10))
                continue
        break

    if status != 200:
        err_out = {
            "ok": False,
            "http_status": status,
            "error": resp_body,
        }
        if status == 429:
            _, accts = _http_json(f"{base}/v1/accounts", timeout=5.0, api_key=args.api_key)
            err_out["accounts"] = accts.get("accounts", []) if isinstance(accts, dict) else []
        print(json.dumps(err_out, ensure_ascii=False, indent=2))
        return 1

    choices = resp_body.get("choices") or []
    assistant_text = ""
    if choices and isinstance(choices[0], dict):
        msg_obj = choices[0].get("message") or {}
        assistant_text = str(msg_obj.get("content") or "")

    messages.append({"role": "assistant", "content": assistant_text})
    if thread_path is not None and not args.cleanup:
        _save_thread_state(
            thread_path,
            messages,
            model=args.model,
            reasoning=effective_reasoning,
        )

    urls = _extract_image_urls(assistant_text)
    out_target = Path(args.out)
    downloaded: list[dict[str, Any]] = []
    download_errors: list[str] = []

    for idx, url in enumerate(urls, start=1):
        if out_target.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            if len(urls) == 1:
                dest = out_target
            else:
                dest = out_target.with_name(f"{out_target.stem}_{idx}{out_target.suffix}")
        else:
            dest = out_target / f"image_{int(time.time())}_{idx}.png"
        try:
            downloaded.append(_download_image(url, dest, api_url=base))
        except Exception as exc:  # noqa: BLE001
            download_errors.append(f"{url}: {exc}")

    cleanup_result: Any = None
    if args.cleanup:
        _, cleanup_result = _http_json(
            f"{base}/v1/conversations/delete-by-messages",
            method="POST",
            payload={"messages": messages},
            timeout=30.0,
            api_key=args.api_key,
        )

    result = {
        "ok": bool(downloaded),
        "model_used": resp_body.get("model", args.model),
        "reasoning_effort": effective_reasoning or None,
        "images_found": len(urls),
        "files": downloaded,
        "download_errors": download_errors,
        "assistant_text": assistant_text[:600],
        "thread_file": str(thread_path.resolve()) if (thread_path and not args.cleanup) else None,
        "cleanup": cleanup_result,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if downloaded else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate, edit, and manage images via the local LightGPT proxy."
    )
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="LightGPT proxy base URL (env LIGHTGPT_API_URL; default local proxy)")
    parser.add_argument(
        "--api-key",
        default=os.environ.get("LIGHTGPT_API_KEY", ""),
        help="Optional Bearer API key (env LIGHTGPT_API_KEY)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Check proxy health, accounts, and available ChatGPT-only models")

    gen = sub.add_parser("generate", help="Generate or iteratively edit an image")
    gen.add_argument("--prompt", default="", help="Image generation/edit prompt")
    gen.add_argument("--prompt-file", default="", help="Read prompt from a UTF-8 text file")
    gen.add_argument("--system", default="", help="Optional system instruction")
    gen.add_argument(
        "--ref",
        action="append",
        default=[],
        help="Path to a local reference image (repeatable for multi-image edits/style)",
    )
    gen.add_argument("--out", required=True, help="Output file path (.png/.jpg/.webp) or directory")
    gen.add_argument(
        "--model",
        default="gpt-6-2-thinking",
        help="ChatGPT-only slug (default: gpt-6-2-thinking; also gpt-6-2, gpt-6-2-instant, gpt-6-thinking, gpt-5-6-thinking, auto)",
    )
    gen.add_argument(
        "--reasoning",
        default="auto",
        choices=["auto", "none", "standard", "extended", "low", "medium", "high"],
        help="Reasoning effort for -thinking models (default: auto -> high for *-thinking, omitted otherwise)",
    )
    gen.add_argument(
        "--thread",
        default="",
        help="Path to a JSON state file to keep/continue the same ChatGPT thread across turns",
    )
    gen.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete the ChatGPT thread after downloading the image (ideal for one-off assets)",
    )
    gen.add_argument("--account", default="", help="Optional x-chatgpt-account email pin")
    gen.add_argument("--timeout", type=float, default=240.0, help="HTTP timeout in seconds")
    gen.add_argument("--retries", type=int, default=2, help="Retries on transient 5xx/network errors")

    lt = sub.add_parser("list-threads", help="List recent ChatGPT threads tracked by the proxy")
    lt.add_argument("--limit", type=int, default=20, help="Maximum number of threads to list")

    sg = sub.add_parser("slice-gif", help="Slice a cols x rows sprite sheet into a looping animated GIF")
    sg.add_argument("--sheet", required=True, help="Path to the generated sprite-sheet image")
    sg.add_argument("--cols", type=int, default=3, help="Number of grid columns (default: 3)")
    sg.add_argument("--rows", type=int, default=2, help="Number of grid rows (default: 2)")
    sg.add_argument("--fps", type=float, default=6.0, help="Frames per second (default: 6)")
    sg.add_argument("--pingpong", action="store_true", help="Append reversed inner frames for out-and-back loop")
    sg.add_argument("--trim-px", type=int, default=0, help="Pixels to trim from each cell edge (removes thin seams)")
    sg.add_argument("--out", required=True, help="Output .gif file path")

    dt = sub.add_parser("delete-thread", help="Delete a ChatGPT thread remotely and locally")
    dt.add_argument("--id", default="", help="ChatGPT conversation_id to delete")
    dt.add_argument("--thread", default="", help="Thread JSON state file to resolve and delete")
    dt.add_argument(
        "--remove-state-file",
        action="store_true",
        help="Also delete the local thread JSON file after remote deletion",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "health":
        return _cmd_health(args)
    if args.command == "list-threads":
        return _cmd_list_threads(args)
    if args.command == "slice-gif":
        return _cmd_slice_gif(args)
    if args.command == "generate":
        return _cmd_generate(args)
    if args.command == "delete-thread":
        return _cmd_delete_thread(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
