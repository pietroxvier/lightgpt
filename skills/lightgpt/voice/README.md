# LightGPT Voice & Narration Branch (`POST /v1/audio/speech` + WebRTC `/voice`)

Use this branch whenever the user needs **neural voice narration (TTS audio files)** or **real-time conversational voice**. Never fall back to robotic OS TTS (`pyttsx3`, `SAPI`, `espeak`, `gTTS`) when LightGPT is available.

**CLI helper (stdlib-only Python 3.10+):** [scripts/lightgpt_tts.py](./scripts/lightgpt_tts.py)

---

## 1. Voice Catalog — Languages, Gender & Characteristics

ChatGPT's 9 neural voices are **multilingual**: each voice speaks **Portuguese (PT-BR)**, **Spanish (ES)**, **English (EN)**, and other major languages naturally according to the text/language (`language_code` in `/voice` WebRTC, or the language of `--text` in `POST /v1/audio/speech`).

> **Spanish note:** In Spanish, ChatGPT's neural engine naturally leans toward **Rioplatense / Argentine Spanish** by default unless directed otherwise.

### Female Voices

| Slug (`--voice`) | Display Name | Native Accent Baseline | Languages | Characteristics & Best Use |
| --- | --- | --- | --- | --- |
| `maple` | **Maple** | American English | Multilingual (PT-BR, ES, EN, ...) | Cheerful, candid, warm, and expressive. Great default for friendly narrations, assistants, and upbeat explainers. |
| `vale` | **Vale** | British English | Multilingual (PT-BR, ES, EN, ...) | Bright, inquisitive, crisp articulation, light energy. Great for storytelling, tutorials, and engaging character voices. |
| `juniper` | **Juniper** | American English | Multilingual (PT-BR, ES, EN, ...) | Open, upbeat, warm, and welcoming. Ideal for onboarding, podcasts, and conversational narration. |
| `glimmer` *(alias: `sol`)* | **Sol** | American English | Multilingual (PT-BR, ES, EN, ...) | Savvy, relaxed, smooth, slightly understated. Great for calm narrations, tech demos, and poised personas. |

### Male Voices

| Slug (`--voice`) | Display Name | Native Accent Baseline | Languages | Characteristics & Best Use |
| --- | --- | --- | --- | --- |
| `ember` | **Ember** | American English | Multilingual (PT-BR, ES, EN, ...) | Confident, optimistic, energetic. Great for announcements, trailers, and motivational narration. |
| `cove` | **Cove** | American English | Multilingual (PT-BR, ES, EN, ...) | Composed, direct, grounded, neutral. Ideal for documentaries, technical briefs, and clear instructional audio. |
| `breeze` | **Breeze** | American English | Multilingual (PT-BR, ES, EN, ...) | Animated, earnest, expressive. Good for dynamic dialogue and casual narration. |
| `orbit` *(alias: `spruce`)* | **Spruce** | American English | Multilingual (PT-BR, ES, EN, ...) | Calm, deep, affirming, steady. Ideal for meditation, serious narration, and reassuring guidance. |
| `fathom` *(alias: `arbor`)* | **Arbor** | British English | Multilingual (PT-BR, ES, EN, ...) | Easygoing, versatile, warm, articulate. Great for audiobooks, long-form reading, and British-inflected narration. |

*(OpenAI TTS aliases `alloy`, `echo`, `fable`, `onyx`, `nova`, `shimmer`, `ash`, `coral`, `sage` are also accepted and mapped automatically.)*

---

## 2. Generate a Narration Audio File (`speak`)

```powershell
python "<skill-dir>/voice/scripts/lightgpt_tts.py" speak `
  --voice maple `
  --format mp3 `
  --text "Olá! Bem-vindo ao LightGPT." `
  --out "<output.mp3>"
```

- **Formats:** `mp3` (default, `audio/mpeg`) or `aac` (`audio/aac`).
- **From a script file:** pass `--text-file "<narration.txt>"` for multi-paragraph scripts.
- **Thread hygiene:** temporary ChatGPT threads created for synthesis are deleted automatically unless `--keep-thread` is passed.
- **Verify:** check `"ok": true` and `"bytes" > 0` in the JSON output.

### List live account voices
```powershell
python "<skill-dir>/voice/scripts/lightgpt_tts.py" voices
```

---

## 3. Real-Time Conversational Voice (`GET /voice`)

For live two-way microphone conversations (WebRTC `/realtime/wm` + DataChannel `oai-events` + live captions + barge-in):
- Open **`http://127.0.0.1:4035/voice`** in the browser (or click **🎙 Voz** in LightGPT Desktop).
- Configure **Voz** and **Idioma** (`auto`, `pt`, `es`, `en`) under **Configurações avançadas**, or pass `voice` and `language_code` directly to `POST /api/voice/session`.
