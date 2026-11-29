---
name: lightgpt
description: >-
  MANDATORY unified skill for: (1) generating/editing/animating images and GIFs,
  (2) generating neural voice narrations (TTS audio MP3/AAC) or real-time voice,
  AND (3) providing a visual-analysis agent in text for non-vision / text-only
  agents that need to inspect images, screenshots, UI captures, or diagrams via
  the local LightGPT ChatGPT proxy (http://127.0.0.1:4035). Activate immediately
  whenever the user or task needs raster images/GIFs, voiceovers/TTS audio, OR
  when a text-only agent receives an image, takes a screenshot, or needs visual
  details in text. NEVER improvise fake SVG/CSS art instead of images, NEVER use
  generic/robotic offline TTS (pyttsx3, gTTS, OS SAPI, espeak), and NEVER open
  multiple separate ChatGPT chats for screenshots in the same task.
---

# LightGPT — Unified Image, Voice & Vision Skill

Local OpenAI-compatible ChatGPT proxy at `http://127.0.0.1:4035` with automatic Waterfox session renewal. Choose the branch matching your task:

---

## Branch 1 — Image & Animated GIF Generation (`image/`)

**When to use:** Generating illustrations, UI mockups, product photos, game art, editing reference images (`--ref`), or animating a static reference photo into a looping GIF.

1. Read [image/README.md](./image/README.md) (and [image/prompt-engineering.md](./image/prompt-engineering.md) or [image/gif-animation.md](./image/gif-animation.md) for GIFs).
2. Run [image/scripts/lightgpt_img.py](./image/scripts/lightgpt_img.py) (`health`, `generate`, `slice-gif`, `delete-thread`) using `gpt-6-2-thinking` + `--reasoning high` by default.
3. Inspect every generated file with vision (`read_file` / `Read`, or Branch 3 `vision/` if your model is text-only) before delivering.

---

## Branch 2 — Voice Narration & Realtime Voice (`voice/`)

**When to use:** Generating spoken narrations / voiceovers (`MP3` / `AAC` via `POST /v1/audio/speech`), listing neural voices, or starting a live WebRTC voice call (`GET /voice`).

1. Read [voice/README.md](./voice/README.md) for the **complete voice catalog** (languages, gender, and vocal characteristics of all 9 multilingual neural voices).
2. Generate narration audio with [voice/scripts/lightgpt_tts.py](./voice/scripts/lightgpt_tts.py):
   ```powershell
   python "<skill-dir>/voice/scripts/lightgpt_tts.py" speak `
     --voice maple --format mp3 --text "..." --out "<output.mp3>"
   ```

---

## Branch 3 — Visual Agent for Text-Only Agents (`vision/`)

**When to use:** You are a text-only / non-vision agent (or need a second-pair-of-eyes text breakdown) and need to inspect user-provided images, task screenshots, UI states, diagrams, or error dialogs.

1. Read [vision/README.md](./vision/README.md) for `--profile` presets, prompt recipes, and batching rules.
2. Choose `--profile`: `fast` (quick UI/toast checks in ~3s), `balanced` (default: general UI/screenshots), or `deep` (dense OCR, charts, complex architecture diagrams).
3. Run [vision/scripts/lightgpt_vision.py](./vision/scripts/lightgpt_vision.py) **always passing the same `--thread <workdir>/vision_thread.json`** for all images in the same task (uses `/v1/responses` + `previous_response_id` so `vision_thread.json` stays `< 1 KB` without re-uploading prior images):
   ```powershell
   python "<skill-dir>/vision/scripts/lightgpt_vision.py" analyze `
     --profile balanced `
     --image "<img1.png>" --image "<img2.png>" `
     --thread "<workdir>/vision_thread.json" `
     --prompt "Describe layout, verbatim text/errors, and visual issues."
   ```
4. When the task ends, delete the thread with `delete-thread --thread "<workdir>/vision_thread.json" --remove-state-file`.

---

## Which proxy to use (local by default, remote is opt-in)

All scripts resolve the proxy in this order: `--api-url` flag, then env `LIGHTGPT_API_URL`, then the **local** default `http://127.0.0.1:4035`. Likewise `--api-key` / `LIGHTGPT_API_KEY`.

- **Default = the user's own local proxy.** Never switch to a remote proxy on your own.
- **Use a remote (shared) proxy only if the user explicitly asks for it** and gives you its URL and key (e.g. the repo owner's hosted proxy). Set them for the session only:
  ```powershell
  $env:LIGHTGPT_API_URL = "<url given by the user>"
  $env:LIGHTGPT_API_KEY = "<key given by the user>"
  ```
  Never write the key to files, commits, or logs. If a remote call returns 401, ask the user; do not retry or fall back silently to a different proxy.
- Prompts, images and generated media sent to a remote proxy are visible to that proxy's operator: tell the user before sending anything sensitive.

## Proxy Startup & Guardrails

- **If `127.0.0.1:4035` is offline**, start the daemon (`IsDaemon: true`) from `<repo>/proxy`:
  ```powershell
  & ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 4035
  ```
- **Never** print or log cookies, `accessToken` values, or raw `accounts.txt` contents.
- **Never** close or restart the user's Waterfox window without explicit permission.
- **Never** hammer a `429`-rate-limited account with retries.
