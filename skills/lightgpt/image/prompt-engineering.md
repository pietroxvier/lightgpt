# Frontier Prompt Engineering for LightGPT (ChatGPT Native Image Gen)

ChatGPT's native image engine is a multimodal autoregressive model, **not** a keyword/tag diffusion model. Do **not** use Stable Diffusion tag soup (`masterpiece, 8k, trending on artstation, ultra detailed`). Write clear, concrete, art-directed natural language.

---

## 1. The 6-Slot Frontier Prompt Blueprint

Structure every serious image prompt with these 6 slots (omit only what genuinely does not apply):

1. **Intent & Medium** — Explicitly begin with `"Generate an image:"` (prevents text-only replies) + exact medium (`editorial studio photograph`, `high-craft isometric 2D game asset`, `clean SaaS web UI mockup`, `architectural technical diagram`).
2. **Subject & Action** — Concrete focal subject, pose/state, scale, and physical relationship to surroundings.
3. **Composition & Aspect Ratio** — Explicit framing (`16:9 widescreen`, `1:1 square`, `9:16 vertical mobile`, `3:2 landscape`), camera angle (`eye-level`, `3/4 isometric`, `top-down orthographic`, `low-angle hero shot`), focal length/depth of field, and negative space zones (especially if UI/text will be overlaid later).
4. **Lighting, Palette & Materials** — Specific light sources (`warm golden-hour rim light from top-left with cool slate shadow fill`), exact color anchors (hex codes or named swatches: `deep obsidian #0B0F17`, `muted brass #C9A25B`), and surface physics (`brushed anodized aluminum`, `matte uncoated paper grain`, `translucent frosted glass`).
5. **Exact Typography (if any)** — Wrap every literal string in double quotes and specify hierarchy, placement, and font feel:
   - Good: `Top-left headline in bold geometric sans-serif: "NOCTURNE STUDIO". Small subline beneath: "Issue 04 — Lisbon".`
   - Bad: `Add nice title text about music.`
6. **Hard Exclusions (Concrete, Visual)** — State 1–3 specific things to avoid visually (`No watermarks, no extra floating UI chrome, no distorted extra fingers, no busy cluttered background`).

---

## 2. Model & Reasoning Selection Matrix

| Use Case | Recommended Model | `--reasoning` | Why |
| --- | --- | --- | --- |
| **Flagship / Best Quality (Default)** — production assets, UI mockups, typography, multi-ref synthesis | `gpt-6-2-thinking` | `high` *(auto-default)* | Highest spatial, textual, and aesthetic fidelity available |
| Balanced thinking / moderate latency | `gpt-6-2-thinking` | `standard` | Strong planning with faster turnaround |
| Fast exploration / drafts / thumbnails | `gpt-6-2-instant` (or `gpt-6-2`) | *(omit / auto)* | Rapid iteration before committing to flagship render |
| Fallback if `gpt-6-2*` is unavailable | `gpt-6-thinking` or `gpt-5-6-thinking` | `high` | Previous flagship tier |

---

## 3. Multi-Turn Surgical Edits vs Fresh Regeneration

### Keep the same thread (`--thread <state.json>`) when:
- **80%+ of the image is already right** and you need a surgical fix: fix a misspelled word, adjust lighting temperature, remove an artifact, change one element's color, or refine composition.
- You are generating a **character/asset sheet** or **multi-screen UI flow** that must preserve exact visual identity, palette, and proportions from Turn 1.
- **How to prompt a surgical edit:** explicitly lock what must NOT change first:
  > `"Keep the exact same composition, character pose, lighting, and background from the previous image. Only change the jacket from red to matte olive green and fix the sign text to read 'OPEN 24H'."`

### Start a fresh thread (omit `--thread` or delete old state + `--cleanup`) when:
- Composition, style, or framing is fundamentally wrong (ChatGPT tends to anchor heavily to the prior image's silhouette in the same thread).
- You are generating unrelated one-off assets (always pass `--cleanup` so ChatGPT's sidebar stays clean).

---

## 4. Reference Images (`--ref`) Best Practices

You can pass `--ref` multiple times (`--ref layout.png --ref palette.png`). Always tell the model the **exact role** of each attached image:
- **Style transfer:** `"Use the attached image ONLY as a color palette and brush-texture reference. Generate a completely new scene of..."`
- **UI redesign:** `"The attached screenshot is the current UI. Redesign it into a high-craft dark-mode layout preserving all core controls while improving hierarchy and spacing..."`
- **Inpainting / object edit:** `"Edit the attached image directly: preserve the subject and framing exactly, replace the cluttered desk background with a soft-focus minimalist studio wall."`

---

## 5. High-Yield Domain Recipes

### UI / Product Mockup
- Specify viewport (`1440x900 desktop SaaS dashboard` or `390x844 mobile app screen`), grid structure, exact section labels in quotes, realistic domain data (never `Lorem ipsum`), and explicit contrast/surface hierarchy.

### Game Asset / Sprite / Icon
- Specify camera projection (`orthographic front view`, `3/4 top-down isometric`), silhouette readability at small scale, clean uniform lighting, and solid high-contrast chroma backdrop (`centered on a flat solid #00FF00 chroma green background with zero drop shadow`) if you plan to post-process alpha transparency.
  - **Caveat:** ChatGPT often fakes transparency with a checkerboard pattern if asked for "transparent background". Always ask for a **flat solid contrasting background** (or white/black/chroma) and key it out programmatically if true alpha is required.

### Editorial / Product Photography
- Specify lens (`85mm f/2.0`, `35mm documentary`), lighting setup (`softbox key light + subtle rim light`), surface/props, and natural micro-imperfections (avoid plastic CGI sheen).
