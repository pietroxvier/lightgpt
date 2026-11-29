# LightGPT Image Generation — Troubleshooting & Recovery

## 1. Proxy Offline (`http_status: 0` / Connection Refused on `:4035`)
Start the proxy in the background (`IsDaemon: true`):

```powershell
Set-Location "<repo>/proxy"
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 4035
```

Then re-run `lightgpt_img.py health`.

---

## 2. `all N available account(s) failed; last error: models failed` (or 401/403)
- The proxy automatically runs `renew_from_waterfox(pool)` once per failed turn, copying Waterfox's `cookies.sqlite` (`%APPDATA%\Waterfox\Profiles\fwtbafar.default-release`) to a temp dir without closing Waterfox and fetching a fresh session from `https://chatgpt.com/api/auth/session`.
- If the error persists, force a manual check:
  ```powershell
  Set-Location "<repo>/proxy"
  & ".\.venv\Scripts\python.exe" -c "import asyncio; from app.accounts import POOL; from app.waterfox_renew import renew_from_waterfox; POOL.load(); print(asyncio.run(renew_from_waterfox(POOL, force=True)))"
  ```
- If that returns `False`, the user's Waterfox session on `chatgpt.com` itself has expired. Ask the user to open `https://chatgpt.com/` in Waterfox (never close/restart Waterfox without permission, and never print cookies/tokens).

---

## 3. Rate Limit (`HTTP 429`) or Image Quota Refusal
- The proxy detects ChatGPT image-limit refusals (`IMAGE_LIMIT_RE`) and automatically fails over to other accounts if available.
- If all accounts are on cooldown (`429`), **do not retry in a tight loop**. Check `cooldown_s` in the `health` output (`GET /v1/accounts`) and inform the user of the remaining cooldown.

---

## 4. Model Replied With Text Instead of an Image (`images_found: 0`)
Common causes and fixes:
1. **Ambiguous prompt:** ChatGPT interpreted the request as a text/code/description task. Fix: start the prompt explicitly with `"Generate an image:"` or `"Create a visual image directly (do not reply with text only or SVG code):"` and specify the visual scene.
2. **Content/policy refusal:** Read `assistant_text` in the JSON output. Rephrase to remove copyrighted characters, real-person likenesses, or policy-sensitive phrasing.
3. **Anonymous/degraded session:** If `assistant_text` says `"Image generation and image editing require you to be logged in"`, trigger Waterfox session renewal (section 2).

---

## 5. Fake Checkerboard Transparency
If you asked for a "transparent background" and inspecting the image with your native vision tool reveals a baked-in gray/white checkerboard:
- Re-prompt asking for a **flat solid uniform background** (e.g., `#FFFFFF`, `#000000`, or `#00FF00` chroma green, with no cast shadow or gradient) and remove the background cleanly with Python/Pillow if true PNG alpha is required.

---

## 6. Cleaning Up ChatGPT Sidebar History
- For one-off generations, pass `--cleanup` to `lightgpt_img.py generate`.
- To list recent threads tracked by the proxy:
  ```powershell
  python <skill-dir>/scripts/lightgpt_img.py list-threads --limit 20
  ```
- After finishing a multi-turn `--thread state.json` session, clean up with:
  ```powershell
  python <skill-dir>/scripts/lightgpt_img.py delete-thread --thread state.json --remove-state-file
  ```
