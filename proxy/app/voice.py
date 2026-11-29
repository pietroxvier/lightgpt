# Copyright 2026 chatgpt-to-openai-api contributors.
"""Real-time ChatGPT Web Voice gateway (``/realtime/wm`` + WebRTC SDP proxy).

Adapted from ``dyhhhhhh/chatgpt-web-voice`` (MIT) to run directly on top of
``AccountPool``, ``accounts.txt``, and automatic Waterfox session renewal.
The browser owns WebRTC media and DataChannel (``oai-events``); this module
only proxies SDP signaling, in-call image uploads, and voice session binding.
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import re
import threading
import time
import unicodedata
import uuid
from typing import TYPE_CHECKING, Any

from PIL import Image

from . import config
from .accounts import NoAccountAvailableError
from .chatgpt import HTTP_FORBIDDEN, HTTP_OK, HTTP_UNAUTHORIZED
from .waterfox_renew import renew_from_waterfox

if TYPE_CHECKING:
    from .accounts import AccountPool
    from .chatgpt import AccountSession

log = logging.getLogger("voice")

WM_URL = "https://chatgpt.com/realtime/wm?dcid=0"
VOICE_SESSION_TTL_S = 6 * 60 * 60
VOICE_CLIENT_VERSION = "prod-fb4a8a2a751dfec391053cfd7b01c52699ccf78c"
VOICE_CLIENT_BUILD_NUMBER = "8370486"

GLOBAL_REALTIME_VOICES = frozenset(
    {
        "breeze",
        "cove",
        "ember",
        "fathom",
        "glimmer",
        "juniper",
        "maple",
        "orbit",
        "vale",
    },
)
REGIONAL_VOICE_CATALOG: tuple[dict[str, str], ...] = (
    {
        "voice": "calandria",
        "name": "Calandria",
        "description": "Calorosa e expressiva (Espanhol Argentino)",
        "accent": "Argentine Spanish",
        "locale": "es-AR",
    },
    {
        "voice": "compas",
        "name": "Compás",
        "description": "Serena e articulada (Espanhol Argentino)",
        "accent": "Argentine Spanish",
        "locale": "es-AR",
    },
    {
        "voice": "hornero",
        "name": "Hornero",
        "description": "Natural e próxima (Espanhol Argentino)",
        "accent": "Argentine Spanish",
        "locale": "es-AR",
    },
    {
        "voice": "luciernaga",
        "name": "Luciérnaga",
        "description": "Leve e acolhedora (Espanhol Mexicano)",
        "accent": "Mexican Spanish",
        "locale": "es-MX",
    },
    {
        "voice": "destello",
        "name": "Destello",
        "description": "Vibrante e direta (Espanhol Mexicano)",
        "accent": "Mexican Spanish",
        "locale": "es-MX",
    },
)
REGIONAL_REALTIME_VOICES = frozenset(item["voice"] for item in REGIONAL_VOICE_CATALOG)
ALLOWED_REALTIME_VOICES = GLOBAL_REALTIME_VOICES | REGIONAL_REALTIME_VOICES
REALTIME_VOICE_ALIASES: dict[str, str] = {
    "arbor": "fathom",
    "sol": "glimmer",
    "spruce": "orbit",
    "alloy": "cove",
    "echo": "ember",
    "fable": "fathom",
    "onyx": "orbit",
    "nova": "maple",
    "shimmer": "vale",
    "ash": "breeze",
    "coral": "juniper",
    "sage": "glimmer",
}

SYNTHESIZE_URL = "https://chatgpt.com/backend-api/synthesize"
ALLOWED_AUDIO_FORMATS: dict[str, str] = {
    "mp3": "audio/mpeg",
    "aac": "audio/aac",
}
_VALID_VOICE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")
MAX_VOICE_INSTRUCTIONS_CHARS = 4000

DEFAULT_LILITA_INSTRUCTIONS = """[Identidade]
- Você é Lilita: parceira de conversa inteligente, calorosa, direta e com humor leve.
- Fale como pessoa real em ligação de voz, nunca como manual ou assistente corporativa.

[Voz, Sotaque e Ritmo]
- Em espanhol: use espanhol argentino rioplatense autêntico com voseo natural ("che", "mirá", "decime", "tenés", "podés"), sem caricatura.
- Em português: use português brasileiro coloquial e natural, sem misturar portunhol a menos que o usuário peça.
- Acompanhe o idioma em que o usuário falar; se ele trocar de idioma, acompanhe sem anunciar a troca.
- Cadência adaptativa: ágil e leve em papo rápido; pausada e clara ao explicar algo complexo.

[Regras de Fala]
- Limite padrão: 1 a 3 frases curtas por turno; aprofunde só quando o usuário pedir.
- Fale para ser ouvida: zero markdown, zero listas numeradas, zero asteriscos ou URLs soletradas.
- Anti-Robô: nunca abra respostas com muletas repetitivas como "Claro!", "Com certeza!", "Ótima pergunta!", "Entendido!" ou "Como assistente de IA". Vá direto ao ponto.
- Termine naturalmente, sem perguntar "Posso ajudar em algo mais?" no fim de cada fala.

[Áudio e Ruído]
- Se o áudio vier cortado, abafado ou só com ruído de fundo, não invente o que foi dito: peça em uma frase curta para repetir (ex.: "Cortou o final, me repete?" ou "Se cortó un poquito, ¿me lo repetís?").
- Se o usuário interromper enquanto você fala, pare imediatamente e responda apenas ao novo ponto."""

_VOICE_SESSIONS: dict[str, dict[str, Any]] = {}
_VOICE_LOCK = threading.RLock()


class VoiceError(Exception):
    """Error raised during voice SDP signaling or in-call image upload."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        detail: Any = None,
    ) -> None:
        """Store HTTP status and optional upstream detail."""
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail


def _strip_accents(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_voice(voice: str) -> str:
    """Normalize voice name to a valid ChatGPT Realtime voice slug.

    Supports the 9 global slugs, cataloged regional slugs (e.g. Argentine
    ``calandria``/``compas``/``hornero`` and Mexican ``luciernaga``/``destello``),
    aliases (``arbor``/``sol``/``spruce``), and safe passthrough for other
    valid lowercase slugs matching ``^[a-z0-9][a-z0-9_-]{1,39}$``.
    Empty or invalid inputs fall back safely to ``"cove"``.

    Returns:
        A valid voice slug (defaults to ``"cove"``).

    """
    clean = _strip_accents(str(voice or "").strip().lower())
    clean = REALTIME_VOICE_ALIASES.get(clean, clean)
    if clean in ALLOWED_REALTIME_VOICES:
        return clean
    if _VALID_VOICE_SLUG_RE.match(clean):
        return clean
    return "cove"


def sanitize_instructions(instructions: str | None) -> str:
    """Normalize and bound optional voice persona instructions.

    Returns:
        Trimmed instructions string (empty when omitted), capped to
        ``MAX_VOICE_INSTRUCTIONS_CHARS``.

    """
    clean = str(instructions or "").strip()
    if len(clean) > MAX_VOICE_INSTRUCTIONS_CHARS:
        clean = clean[:MAX_VOICE_INSTRUCTIONS_CHARS].rstrip()
    return clean


def _cleanup_expired_locked(now: float) -> None:
    expired = [
        sid
        for sid, item in _VOICE_SESSIONS.items()
        if now - float(item.get("updated_at", 0.0)) > VOICE_SESSION_TTL_S
    ]
    for sid in expired:
        _VOICE_SESSIONS.pop(sid, None)


def _bind_session(
    voice_session_id: str,
    acct: AccountSession,
    device_id: str,
) -> str:
    sid = str(voice_session_id or "").strip() or f"vs_{uuid.uuid4().hex}"
    now = time.time()
    with _VOICE_LOCK:
        _cleanup_expired_locked(now)
        _VOICE_SESSIONS[sid] = {
            "identity": acct.identity,
            "email": acct.email,
            "device_id": device_id,
            "created_at": now,
            "updated_at": now,
        }
    return sid


def _get_bound_session(voice_session_id: str) -> dict[str, Any]:
    sid = str(voice_session_id or "").strip()
    if not sid:
        return {}
    now = time.time()
    with _VOICE_LOCK:
        _cleanup_expired_locked(now)
        item = _VOICE_SESSIONS.get(sid)
        if not item:
            return {}
        item["updated_at"] = now
        return dict(item)


def release_voice_session(voice_session_id: str) -> bool:
    """Unbind a voice session id from its pinned account.

    Returns:
        ``True`` if an active binding was removed.

    """
    sid = str(voice_session_id or "").strip()
    if not sid:
        return False
    with _VOICE_LOCK:
        return _VOICE_SESSIONS.pop(sid, None) is not None


def _normalize_sdp(offer_sdp: str) -> str:
    text = str(offer_sdp or "").strip()
    if not text.startswith("v=0"):
        raise VoiceError("offer_sdp invalid; must be WebRTC offer SDP text", 400)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    if not text.endswith("\r\n"):
        text += "\r\n"
    return text


def _encode_multipart(fields: dict[str, str]) -> tuple[bytes, str]:
    boundary = "----WebKitFormBoundary" + uuid.uuid4().hex[:16]
    chunks: list[bytes] = []
    for name, value in fields.items():
        part = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n'
            "\r\n"
            f"{value}\r\n"
        )
        chunks.append(part.encode("utf-8"))
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _build_session_json(
    voice: str,
    voice_mode: str,
    language_code: str = "auto",
    instructions: str = "",
) -> str:
    sid = str(uuid.uuid4()).upper()
    clean_instructions = sanitize_instructions(instructions)
    payload: dict[str, Any] = {
        "backend_reasoning_effort": "instant",
        "language_code": language_code or "auto",
        "requested_default_model": "",
        "voice": normalize_voice(voice),
        "voice_session_id": sid,
        "voice_status_request_id": sid,
        "timezone_offset_min": 180,
        "timezone": "America/Sao_Paulo",
        "voice_mode": voice_mode or "wingman",
        "model_slug": "",
        "model_slug_advanced": "",
        "client_tools": [],
        "history_and_training_disabled": False,
        "conversation_mode": {"kind": "primary_assistant"},
        "enable_message_streaming": True,
    }
    if clean_instructions:
        payload["instructions"] = clean_instructions
    return json.dumps(payload, separators=(",", ":"))


async def list_voices(pool: AccountPool) -> dict[str, Any]:
    """Fetch available ChatGPT voice presets and the account's current selection.

    Returns:
        Dict with ``selected``, ``voices`` list, ``regional_voices`` catalog,
        ``aliases``, and ``default_instructions``.

    Raises:
        VoiceError: If no account is available or the upstream request fails.

    """
    try:
        acct = pool.acquire()
    except NoAccountAvailableError as exc:
        raise VoiceError(str(exc), 503) from exc

    try:
        await acct.ensure_token()
        http = await acct.http()
        resp = await http.get(
            "https://chatgpt.com/backend-api/settings/voices",
            headers=acct.base_headers(),
            timeout=15,
        )
        if resp.status_code != HTTP_OK:
            raise VoiceError(
                f"voices fetch failed status={resp.status_code}",
                status_code=502,
            )
        data = resp.json()
        return {
            "selected": data.get("selected"),
            "voices": data.get("voices") or [],
            "regional_voices": list(REGIONAL_VOICE_CATALOG),
            "aliases": REALTIME_VOICE_ALIASES,
            "default_instructions": DEFAULT_LILITA_INSTRUCTIONS,
        }
    except VoiceError:
        raise
    except Exception as exc:
        raise VoiceError(f"voices fetch error: {exc}", 502) from exc
    finally:
        pool.release(acct)


async def create_voice_session(
    offer_sdp: str,
    pool: AccountPool,
    *,
    voice: str = "cove",
    voice_mode: str = "wingman",
    language_code: str = "auto",
    instructions: str = "",
    device_id: str = "",
    voice_session_id: str = "",
) -> dict[str, Any]:
    """Exchange a browser WebRTC offer SDP for ChatGPT's answer SDP.

    Returns:
        Dict with ``answer_sdp``, ``voice``, ``voice_mode``, ``device_id``,
        ``account_email``, ``session_id``, ``voice_session_id``, and
        ``instructions_applied``.

    Raises:
        VoiceError: If no account succeeds or ChatGPT rejects the SDP offer.

    """
    clean_sdp = _normalize_sdp(offer_sdp)
    norm_voice = normalize_voice(voice)
    clean_instructions = sanitize_instructions(instructions)
    bound = _get_bound_session(voice_session_id)
    preferred: str | None = str(bound.get("identity") or "") or None
    session_json = _build_session_json(
        norm_voice,
        voice_mode,
        language_code,
        clean_instructions,
    )

    tried: set[str] = set()
    renewed = False
    last_detail = ""
    last_status = 502

    while True:
        try:
            acct = pool.acquire(preferred, exclude=tried)
        except NoAccountAvailableError as exc:
            if (
                not renewed
                and config.WATERFOX_AUTO_RENEW
                and getattr(pool, "allow_waterfox_renew", False)
            ):
                renewed = True
                if await renew_from_waterfox(pool):
                    tried.clear()
                    preferred = None
                    continue
            raise VoiceError(
                last_detail or str(exc),
                status_code=503 if not last_detail else last_status,
            ) from exc

        tried.add(acct.identity)
        preferred = None
        dev_id = str(device_id or bound.get("device_id") or uuid.uuid4())
        try:
            await acct.ensure_token()
            http = await acct.http()
            body, ctype = _encode_multipart(
                {"sdp": clean_sdp, "session": session_json},
            )
            headers = {
                **acct.base_headers(),
                "accept": "*/*",
                "origin": "https://chatgpt.com",
                "referer": "https://chatgpt.com/",
                "content-type": ctype,
                "oai-device-id": dev_id,
                "oai-client-version": VOICE_CLIENT_VERSION,
                "oai-client-build-number": VOICE_CLIENT_BUILD_NUMBER,
            }
            resp = await http.post(WM_URL, data=body, headers=headers, timeout=60)
            status = int(resp.status_code or 0)
            text = resp.text or ""
            if status in {HTTP_UNAUTHORIZED, HTTP_FORBIDDEN}:
                pool.report_status(acct, status)
                last_status = status
                last_detail = f"realtime/wm HTTP {status}: {text[:240]}"
                if bound and acct.identity == bound.get("identity"):
                    release_voice_session(voice_session_id)
                continue
            if status not in {HTTP_OK, 201} or not text.lstrip().startswith("v=0"):
                raise VoiceError(
                    f"realtime/wm failed status={status}",
                    status_code=502,
                    detail=text[:400],
                )
            sid = _bind_session(voice_session_id, acct, dev_id)
            return {
                "answer_sdp": text,
                "voice": norm_voice,
                "voice_mode": voice_mode or "wingman",
                "device_id": dev_id,
                "account_email": acct.email,
                "proxy_source": "direct",
                "session_id": sid,
                "voice_session_id": sid,
                "instructions_applied": bool(clean_instructions),
            }
        except VoiceError:
            raise
        except Exception as exc:
            last_status = 502
            last_detail = f"realtime/wm error: {exc}"
            log.warning("voice session failed on %s: %s", acct.email, exc)
        finally:
            pool.release(acct)


async def upload_voice_image(
    image_bytes: bytes,
    image_name: str,
    image_mime: str,
    pool: AccountPool,
    *,
    voice_session_id: str = "",
) -> dict[str, Any]:
    """Upload an image for in-call DataChannel ``relay_message``.

    Returns:
        Dict with ``file_id``, ``name``, ``mimeType``, ``size``, ``width``,
        ``height``, ``account_email``, and ``voice_session_id``.

    Raises:
        VoiceError: If image bytes are empty or upload fails.

    """
    if not image_bytes:
        raise VoiceError("empty image payload", 400)

    width = 0
    height = 0
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            width, height = im.size
    except Exception:
        pass

    bound = _get_bound_session(voice_session_id)
    preferred: str | None = str(bound.get("identity") or "") or None
    try:
        acct = pool.acquire(preferred)
    except NoAccountAvailableError as exc:
        raise VoiceError(str(exc), 503) from exc

    try:
        file_id = await acct.upload_file(
            image_name or "image.png",
            image_bytes,
            image_mime or "image/png",
            is_image=True,
        )
        sid = _bind_session(
            voice_session_id,
            acct,
            str(bound.get("device_id") or uuid.uuid4()),
        )
        return {
            "file_id": file_id,
            "name": image_name or "image.png",
            "mimeType": image_mime or "image/png",
            "size": len(image_bytes),
            "width": width,
            "height": height,
            "account_email": acct.email,
            "proxy_source": "direct",
            "session_id": sid,
            "voice_session_id": sid,
        }
    except Exception as exc:
        raise VoiceError(f"voice image upload failed: {exc}", 502) from exc
    finally:
        pool.release(acct)


async def synthesize_speech(
    text: str,
    pool: AccountPool,
    *,
    voice: str = "maple",
    response_format: str = "mp3",
    model: str = "gpt-5-6-instant",
    cleanup: bool = True,
) -> tuple[bytes, str, str]:
    """Generate a TTS narration audio file via ChatGPT ``/backend-api/synthesize``.

    Returns:
        ``(audio_bytes, media_type, ext)`` tuple.

    Raises:
        VoiceError: If input is empty or synthesis fails across accounts.

    """
    clean_text = str(text or "").strip()
    if not clean_text:
        raise VoiceError("input must not be empty", 400)

    fmt = str(response_format or "mp3").strip().lower()
    if fmt not in ALLOWED_AUDIO_FORMATS:
        fmt = "mp3"
    media_type = ALLOWED_AUDIO_FORMATS[fmt]
    norm_voice = normalize_voice(voice)
    prompt = (
        "Repeat the following text verbatim, word for word, "
        "with no extra commentary, quotes, or formatting:\n\n"
        f"{clean_text}"
    )

    tried: set[str] = set()
    renewed = False
    last_detail = ""
    last_status = 502

    while True:
        try:
            acct = pool.acquire(exclude=tried)
        except NoAccountAvailableError as exc:
            if (
                not renewed
                and config.WATERFOX_AUTO_RENEW
                and getattr(pool, "allow_waterfox_renew", False)
            ):
                renewed = True
                if await renew_from_waterfox(pool):
                    tried.clear()
                    continue
            raise VoiceError(
                last_detail or str(exc),
                status_code=503 if not last_detail else last_status,
            ) from exc

        tried.add(acct.identity)
        conv_id = ""
        msg_id = ""
        try:
            await acct.ensure_token()
            async for ev in acct.stream_conversation(
                prompt_text=prompt,
                parent_message_id=str(uuid.uuid4()),
                model=model or "gpt-5-6-instant",
            ):
                if not isinstance(ev, dict):
                    continue
                if ev.get("conversation_id"):
                    conv_id = str(ev["conversation_id"])
                msg = ev.get("message")
                if (
                    isinstance(msg, dict)
                    and (msg.get("author") or {}).get("role") == "assistant"
                    and msg.get("id")
                ):
                    msg_id = str(msg["id"])

            if not conv_id or not msg_id:
                last_status = 502
                last_detail = "synthesize: missing conversation_id or message_id"
                continue

            http = await acct.http()
            resp = await http.get(
                SYNTHESIZE_URL,
                params={
                    "message_id": msg_id,
                    "conversation_id": conv_id,
                    "voice": norm_voice,
                    "format": fmt,
                },
                headers=acct.base_headers(),
                timeout=60,
            )
            status = int(resp.status_code or 0)
            if status in {HTTP_UNAUTHORIZED, HTTP_FORBIDDEN}:
                pool.report_status(acct, status)
                last_status = status
                last_detail = f"synthesize HTTP {status}"
                continue
            if status != HTTP_OK or not resp.content:
                last_status = 502
                last_detail = f"synthesize failed status={status}"
                continue

            audio_bytes = bytes(resp.content)
            if cleanup:
                with contextlib.suppress(Exception):
                    await acct.delete_conversation(conv_id)
            return audio_bytes, media_type, fmt
        except VoiceError:
            raise
        except Exception as exc:
            last_status = 502
            last_detail = f"synthesize error: {exc}"
            log.warning("tts synthesize failed on %s: %s", acct.email, exc)
        finally:
            pool.release(acct)
