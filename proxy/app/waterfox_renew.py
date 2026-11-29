# Copyright 2026 chatgpt-to-openai-api contributors.
"""Automatic ChatGPT session renewal from a local Waterfox profile.

Copies ``cookies.sqlite`` (plus ``-wal``/``-shm``) into a temporary directory
so Waterfox never needs to be closed or locked, extracts ``chatgpt.com`` and
``openai.com`` cookies in Netscape format, fetches a fresh session from
``https://chatgpt.com/api/auth/session`` via ``curl_cffi``, atomically updates
``accounts.txt``, and refreshes the live ``AccountPool``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import shutil
import sqlite3
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from curl_cffi.requests import AsyncSession

from . import config
from .accounts import _exclusive_lock, _track_task, render_block_body
from .chatgpt import (
    BLOCK_RE,
    HTTP_OK,
    AccountSession,
    _jwt_exp,
    _parse_expires,
    block_identity,
)

if TYPE_CHECKING:
    from .accounts import AccountPool

log = logging.getLogger("waterfox_renew")

CHATGPT_SESSION_URL = "https://chatgpt.com/api/auth/session"
WATERFOX_RENEW_COOLDOWN_S = 30.0
PREFERRED_PROFILE_NAME = "fwtbafar.default-release"
SESSION_TIMEOUT_S = 20


@dataclass
class _RenewState:
    lock: asyncio.Lock
    last_attempt_at: float = 0.0


_STATE = _RenewState(lock=asyncio.Lock())


def find_waterfox_cookies_db() -> Path | None:
    """Locate the active Waterfox profile's ``cookies.sqlite`` file.

    Returns:
        Path to ``cookies.sqlite``, or ``None`` when no profile database exists.

    """
    override = getattr(config, "WATERFOX_COOKIES_PATH", "")
    if override:
        candidate = Path(override)
        return candidate if candidate.is_file() else None

    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return None
    profiles_dir = Path(appdata) / "Waterfox" / "Profiles"
    if not profiles_dir.is_dir():
        return None

    preferred = profiles_dir / PREFERRED_PROFILE_NAME / "cookies.sqlite"
    if preferred.is_file():
        return preferred

    for pattern in ("*.default-release*", "*"):
        for profile in sorted(profiles_dir.glob(pattern)):
            db = profile / "cookies.sqlite"
            if db.is_file():
                return db
    return None


def extract_waterfox_cookies(
    cookies_db: Path,
) -> tuple[dict[str, str], list[str]]:
    """Copy ``cookies.sqlite`` to a temp dir and extract ChatGPT/OpenAI cookies.

    Returns:
        A ``(cookies_dict, netscape_lines)`` pair.

    """
    with tempfile.TemporaryDirectory(prefix="wf_cookies_") as tmpdir:
        tmp_dir_path = Path(tmpdir)
        copied_db = tmp_dir_path / "cookies.sqlite"
        shutil.copy2(cookies_db, copied_db)
        for suffix in ("-wal", "-shm"):
            sidecar = cookies_db.with_name(cookies_db.name + suffix)
            if sidecar.is_file():
                with contextlib.suppress(OSError):
                    shutil.copy2(sidecar, tmp_dir_path / sidecar.name)

        conn = sqlite3.connect(copied_db)
        try:
            rows = conn.execute(
                """
                SELECT host, path, isSecure, expiry, name, value, isHttpOnly
                FROM moz_cookies
                WHERE host LIKE '%chatgpt.com' OR host LIKE '%openai.com'
                ORDER BY length(host) ASC, name ASC
                """,
            ).fetchall()
        finally:
            conn.close()

    cookies: dict[str, str] = {}
    raw_lines: list[str] = []
    for host, path, is_secure, expiry, name, value, is_http_only in rows:
        if not name:
            continue
        host_str = str(host)
        path_str = str(path or "/")
        name_str = str(name)
        val_str = str(value or "")
        domain_flag = "TRUE" if host_str.startswith(".") else "FALSE"
        secure_flag = "TRUE" if is_secure else "FALSE"
        exp_int = int(expiry or 0)
        prefix = "#HttpOnly_" if is_http_only else ""
        raw_lines.append(
            f"{prefix}{host_str}\t{domain_flag}\t{path_str}\t"
            f"{secure_flag}\t{exp_int}\t{name_str}\t{val_str}",
        )
        cookies[name_str] = val_str
    return cookies, raw_lines


async def fetch_session_from_cookies(
    cookies: dict[str, str],
) -> tuple[dict[str, Any], dict[str, str]] | None:
    """Query ``/api/auth/session`` using extracted cookies.

    Returns:
        ``(session_json, updated_cookies)`` on success, or ``None`` on failure.

    """
    if not cookies:
        return None
    async with AsyncSession(impersonate=config.IMPERSONATE) as client:
        resp = await client.get(
            CHATGPT_SESSION_URL,
            cookies=cookies,
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept": "application/json",
            },
            timeout=SESSION_TIMEOUT_S,
        )
        if resp.status_code != HTTP_OK:
            log.warning(
                "Waterfox session fetch returned HTTP %s",
                resp.status_code,
            )
            return None
        try:
            data = resp.json()
        except ValueError:
            log.warning("Waterfox session fetch returned non-JSON body")
            return None
        if not isinstance(data, dict) or not data.get("accessToken"):
            log.warning("Waterfox session fetch did not return an accessToken")
            return None
        merged_cookies = dict(cookies)
        for k, v in client.cookies.items():
            if k and v is not None:
                merged_cookies[str(k)] = str(v)
        return data, merged_cookies


def _identity_from_session(sess: dict[str, Any]) -> str | None:
    user = sess.get("user")
    if isinstance(user, dict):
        uid = user.get("id")
        if isinstance(uid, str) and uid:
            return uid
    account = sess.get("account")
    if isinstance(account, dict):
        aid = account.get("id")
        if isinstance(aid, str) and aid:
            return aid
    return None


def _upsert_account_file(
    path: Path,
    identity: str,
    block_body: str,
) -> None:
    """Replace the matching identity block in ``accounts.txt`` or append one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("", encoding="utf-8")
    tmp = path.with_name(path.name + ".tmp")
    with _exclusive_lock(path):
        text = path.read_text(encoding="utf-8")
        out: list[str] = []
        pos = 0
        replaced = False
        block_count = 0
        for m in BLOCK_RE.finditer(text):
            block_count += 1
            if not replaced and block_identity(m.group(1)) == identity:
                out.extend((text[pos : m.start()], block_body.rstrip("\n")))
                pos = m.end()
                replaced = True
        if replaced:
            out.append(text[pos:])
            new_text = "".join(out)
        else:
            sep = "\n" if text and not text.endswith("\n") else ""
            new_text = f"{text}{sep}account {block_count + 1}:\n{block_body}"
        tmp.write_text(new_text, encoding="utf-8")
        tmp.replace(path)


def _apply_to_pool(
    pool: AccountPool,
    identity: str,
    sess: dict[str, Any],
    cookies: dict[str, str],
    raw_cookie_lines: list[str],
) -> None:
    """Update the in-memory pool immediately so retries can proceed."""
    existing = pool.get_account(identity)
    if existing is None:
        pool.load()
        return

    tok = str(sess.get("accessToken") or "")
    fresh_exp = _jwt_exp(tok)
    user = sess.get("user")
    email = (
        str(user.get("email"))
        if isinstance(user, dict) and user.get("email")
        else existing.email
    )
    account = sess.get("account")
    plan = (
        str(account.get("planType"))
        if isinstance(account, dict) and account.get("planType")
        else existing.plan
    )

    existing.session_json = sess
    existing.access_token = tok
    existing.jwt_exp = fresh_exp or existing.jwt_exp
    exp = _parse_expires(sess.get("expires"))
    if exp:
        existing.expires_at = exp
    existing.email = email
    existing.plan = plan
    existing.cookies = dict(cookies)
    existing.raw_cookie_lines = list(raw_cookie_lines)
    existing.refresh_strikes = 0
    existing.state_dirty = False
    existing.dead = False
    existing.cooldown_until = 0.0
    existing.revive_after = 0.0
    old_transport = existing.detach_transport()
    if old_transport is not None:

        async def _close() -> None:
            with contextlib.suppress(Exception):
                await old_transport.close()

        with contextlib.suppress(RuntimeError):
            _track_task(asyncio.get_running_loop().create_task(_close()))


async def renew_from_waterfox(
    pool: AccountPool,
    *,
    force: bool = False,
) -> bool:
    """Attempt to renew ChatGPT account credentials from Waterfox cookies.

    Uses an ``asyncio.Lock`` and a short cooldown so concurrent failed
    requests do not hammer Waterfox or ``chatgpt.com/api/auth/session``.

    Returns:
        ``True`` if an account was successfully renewed and loaded into ``pool``.

    """
    async with _STATE.lock:
        now = time.time()
        if (
            not force
            and _STATE.last_attempt_at > 0.0
            and now - _STATE.last_attempt_at < WATERFOX_RENEW_COOLDOWN_S
        ):
            return False
        _STATE.last_attempt_at = now

        cookies_db = find_waterfox_cookies_db()
        if cookies_db is None:
            log.warning("Waterfox cookies.sqlite not found; cannot auto-renew")
            return False

        cookies, raw_lines = extract_waterfox_cookies(cookies_db)
        if not cookies:
            log.warning("No chatgpt.com/openai.com cookies found in Waterfox")
            return False

        fetched = await fetch_session_from_cookies(cookies)
        if fetched is None:
            return False
        sess, merged_cookies = fetched
        identity = _identity_from_session(sess)
        if not identity:
            log.warning("Waterfox session JSON missing user/account identity")
            return False

        temp_acct = AccountSession(
            {
                "identity": identity,
                "session": sess,
                "cookies": merged_cookies,
                "raw_cookie_lines": raw_lines,
            },
        )
        block_body = render_block_body(temp_acct)
        _upsert_account_file(config.ACCOUNTS_FILE, identity, block_body)
        _apply_to_pool(pool, identity, sess, merged_cookies, raw_lines)
        log.info("Renewed ChatGPT session from Waterfox for %s", temp_acct.email)
        return True
