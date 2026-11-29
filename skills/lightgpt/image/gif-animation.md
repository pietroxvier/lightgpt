# Animating Static Photos & Creating High-Craft GIFs via LightGPT

Curated prompting and workflow playbook for turning a static reference photo (`--ref`) into a clean, consistent, seamless looping GIF through the LightGPT ChatGPT proxy (`gpt-6-2-thinking` + `--reasoning high`).

---

## 1. The 4-Lock Consistency Framework (Core Principles)

Because multimodal image/GIF models generate sequential frames rather than tracking physical 3D vectors, unconstrained animation prompts cause **background wobble, facial morphing, and jumpy loops**. Every animation prompt must enforce 4 explicit locks:

1. **Camera Lock:** Explicitly command a locked tripod viewpoint (`"Locked front-on tripod camera, static framing, zero panning, zero zooming, zero camera shake"`).
2. **Identity & Environment Lock:** Anchor everything that must stay frozen (`"Keep the background environment, architecture, lighting, color grading, clothing, and facial geometry strictly identical to the reference photo across every frame"`).
3. **Isolated Micro-Motion (The #1 Rule & 9-Frame Rule):**
   - ChatGPT's native GIF generator works best on short cycles (~6–9 frames).
   - Limit motion to **1 or at most 2 localized elements** (e.g., blinking, rising steam, swaying hair strands, flickering neon glow, gentle breathing, hand wave, falling rain/petals).
   - **Avoid** asking for simultaneous full-body movement, fast running, camera orbits, and background changes — that triggers severe morphing.
   - **Real human photos:** Avoid heavy facial distortion; prefer subtle expressions (soft blink, slight smile) or keep the face completely static while animating hair, clothes, lighting, or surrounding atmospheric elements.
4. **Seamless Loop Hook (Out-and-Back / Cyclical Path):**
   - Never describe a one-way motion that snaps back abruptly.
   - Explicitly specify a **cyclical or palindrome progression** (`"Start in the exact pose of the reference photo -> move smoothly to peak state -> return smoothly to the exact starting state so the final frame bridges seamlessly into frame 1 for a perfect infinite loop"`).

---

## 2. Route A — Native ChatGPT Image-to-GIF (Primary)

Best when letting `gpt-6-2-thinking` (`--reasoning high`) generate the animated GIF directly from the reference photo.

### Master Prompt Template (Photo → Animated GIF)

```text
Create a short, seamless looping animated GIF directly from the uploaded reference photo.

Motion (animate ONLY these elements):
- [Describe the 1–2 specific localized motions requested by the user, with physical nuance and gentle cadence, e.g., "soft warm steam curling slowly upward from the coffee mug and subtle twinkling reflections on the window rain"].
- Progression: start in the exact state of the reference photo, reach a smooth gentle peak midway, and ease back so the final frame matches the first frame for an invisible infinite loop.

Strict consistency locks (DO NOT change):
- Locked tripod camera with identical framing, focal length, and composition in every frame (zero pan, zoom, or tilt).
- Keep the subject's facial features, proportions, clothing, pose, lighting, color palette, and entire background 100% static and identical to the reference photo.
- No morphing, no flickering textures, no added text, no watermarks.
```

### Command (Keep Thread Open for Iterative Fixes)

```powershell
python "<skill-dir>/scripts/lightgpt_img.py" generate `
  --model gpt-6-2-thinking --reasoning high `
  --ref "<reference-photo.png>" `
  --prompt "<master prompt above>" `
  --out "<workdir>/anim_v1.gif" `
  --thread "<workdir>/gif_thread.json"
```

### Surgical Multi-Turn Fixes (Same `--thread`)

If Turn 1 has a localized flaw, do **not** start over — fix it on the same thread:
- **Background drift / wobble:**
  > `"Regenerate the GIF locking the background 100% static pixel-for-pixel. Keep every architectural line, wall texture, and lighting tone identical across all frames; allow ONLY [moving element] to animate."`
- **Face morphing on a portrait:**
  > `"Keep the person's face, eyes, and head completely frozen and identical to the uploaded reference photo across every frame. Restrict all motion strictly to [hair strands / background / prop]."`
- **Speed / cadence adjustment:**
  > `"Keep the exact same frames and visual consistency, but make the animation loop smoother and slightly slower with a gentler transition back to frame 1."`

---

## 3. Route B — Sprite Sheet Grid → Local GIF Assembly (Precision Fallback)

Use Route B if:
- ChatGPT returns a static PNG instead of an animated `.gif` (`frames: 1` or `.png` output), OR
- You need exact frame rate (`--fps`), ping-pong looping (`--pingpong`), or strict per-frame choreography.

### Master Prompt Template (Reference Photo → 3x2 Frame Grid)

> **Stability tip:** `2x2` (4 frames) and `3x2` (6 frames) grids are far more consistent than crowded `4x4` grids.

```text
Generate a clean animation frame grid based strictly on the uploaded reference photo.

Layout:
- Exactly 6 equal-sized panels arranged in a 3-column by 2-row grid (reading left-to-right, top-to-bottom: Frame 1 to Frame 6).
- Every panel must have the exact same dimensions, identical crop, and zero borders, zero grid lines, and zero frame numbers.

Frame-by-frame motion (animate ONLY [requested element]):
- Frame 1: Exact starting state matching the uploaded reference photo.
- Frame 2: Early subtle motion (~33% toward peak).
- Frame 3: Mid-high motion (~66% toward peak).
- Frame 4: Peak motion state.
- Frame 5: Smooth return (~50% back toward start).
- Frame 6: Almost back to starting pose, bridging seamlessly into Frame 1.

Strict consistency locks:
- Locked tripod camera, identical scale and bounding box, identical lighting, identical background, and identical subject identity across all 6 panels.
- Only [requested element] changes between frames. No text, no borders, no watermarks.
```

### Slice & Assemble into a Looping GIF

```powershell
# 1. Generate the 3x2 sheet
python "<skill-dir>/scripts/lightgpt_img.py" generate `
  --model gpt-6-2-thinking --reasoning high `
  --ref "<reference-photo.png>" `
  --prompt "<3x2 grid prompt>" `
  --out "<workdir>/sheet.png" `
  --thread "<workdir>/gif_thread.json"

# 2. Inspect sheet.png with vision first, then slice into an optimized GIF
python "<skill-dir>/scripts/lightgpt_img.py" slice-gif `
  --sheet "<workdir>/sheet.png" `
  --cols 3 --rows 2 --fps 6 --out "<workdir>/final.gif"
```

*(Pass `--pingpong` for smooth out-and-back breathing/glowing loops on `2x2` or `3x2` sheets, or `--trim-px 2` if thin edge seams appear between cells.)*

---

## 4. Mandatory GIF Visual QA Rubric

Before delivering any GIF, inspect it (or its sprite sheet / extracted keyframes) with your native vision tool and verify all 5 points:

1. **Format & Frame Count:** Confirm output is a valid animated `.gif` (`frames > 1` in CLI JSON output) and not a 1-frame static image.
2. **Identity Fidelity:** Subject's face, silhouette, and key colors match the `--ref` photo with no uncanny morphing.
3. **Background Stability:** Static background elements do not wobble, shift perspective, or change color between frames.
4. **Motion Isolation:** Only the user-requested elements animate, with natural physics and no jitter/glitches.
5. **Loop Continuity:** End state flows cleanly back into frame 1 without an abrupt snap.

When satisfied, clean up the temporary ChatGPT thread (`delete-thread --thread <workdir>/gif_thread.json --remove-state-file`) and deliver the final `.gif` path.
