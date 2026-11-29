# LightGPT Vision Branch — Visual Agent for Text-Only Agents

Use this branch whenever a **text-only / non-vision agent** needs an accurate textual description or diagnosis of:
- An image uploaded/provided by the user
- Screenshots captured during a task (e.g., Playwright, browser, desktop UI)
- Visual assets, charts, diagrams, or error dialogs encountered mid-task

**CLI helper (stdlib-only Python 3.10+):** [scripts/lightgpt_vision.py](./scripts/lightgpt_vision.py)

---

## 1. Speed & Depth Profiles (`--profile`)

| `--profile` | Model | Reasoning | When to Use |
| --- | --- | --- | --- |
| `fast` | `gpt-6-2-instant` | `none` | Quick UI state checks, button/toast visibility, simple layout checks (~3s) |
| `balanced` *(default)* | `gpt-6-2-thinking` | `standard` | Standard UI audits, multi-screenshot comparisons, error dialog inspection |
| `deep` | `gpt-6-2-thinking` | `high` | Dense OCR, complex charts/diagrams, subtle CSS alignment/contrast debugging |

- **Override precedence:** Passing `--model` or `--reasoning` explicitly overrides the corresponding `--profile` default (and if a non-`-thinking` `--model` is passed without `--reasoning`, reasoning automatically resolves to `none`).

---

## 2. Golden Rules & Architecture

1. **One Lightweight Thread Per Task (`--thread`):**
   - **Never** open a separate ChatGPT chat for each screenshot in the same task.
   - `lightgpt_vision.py` uses `POST /v1/responses` (`previous_response_id`), storing only lightweight IDs and metadata (`schema_version: 2`, `< 1 KB`, **zero base64** on disk) in `vision_thread.json`.
   - Follow-up calls on the same `--thread` continue the exact same ChatGPT `conversation_id` without re-uploading earlier images.
2. **Automatic Image Labeling & Safe Batching:**
   - Every attached image is validated (PNG/JPEG/WEBP/GIF magic bytes + dimensions) before network I/O and automatically labeled inline as `[Image k: <filename> (<WxH>)]`.
   - Default `--max-images-per-turn` is **`4`** (safe across Free and Plus; configurable up to **`10`** on Plus). Passing more images automatically chunks them into observation turns + a final synthesis turn **within the same `--thread`**.
3. **Clean Up When the Task Ends:**
   - Run `delete-thread --thread "<workdir>/vision_thread.json" --remove-state-file` when the task is complete (or pass `--cleanup` for a strictly one-off check).

---

## 3. Commands

### First Screenshot / Batch in a Task (Creates `< 1 KB` Thread State)
```powershell
python "<skill-dir>/vision/scripts/lightgpt_vision.py" analyze `
  --profile balanced `
  --image "<screenshot1.png>" `
  --image "<screenshot2.png>" `
  --thread "<workdir>/vision_thread.json" `
  --prompt "Describe the exact layout, all visible text verbatim, any overlapping/clipped elements, and error states."
```

### Fast Follow-Up Screenshot in the **Same** Task (Reuses Same Chat)
```powershell
python "<skill-dir>/vision/scripts/lightgpt_vision.py" analyze `
  --profile fast `
  --image "<screenshot_after.png>" `
  --thread "<workdir>/vision_thread.json" `
  --prompt "Compare this updated screenshot against the previous one. Did the overlapping header and contrast issue get fixed?"
```

### Follow-Up Question Without New Images (Same Chat)
```powershell
python "<skill-dir>/vision/scripts/lightgpt_vision.py" analyze `
  --profile fast `
  --thread "<workdir>/vision_thread.json" `
  --prompt "What is the exact text inside the top-right button from the last screenshot?"
```

### Clean Up Thread After Task Completion
```powershell
python "<skill-dir>/vision/scripts/lightgpt_vision.py" delete-thread `
  --thread "<workdir>/vision_thread.json" --remove-state-file
```

---

## 4. Recommended Prompts by Task Type

- **UI / Playwright Audit (`--profile balanced`):**
  `"List: (1) visible sections and hierarchy, (2) any clipped, overlapping, or misaligned elements, (3) contrast/legibility issues, (4) exact text of all buttons, badges, and errors."`
- **Error Dialog / Terminal OCR (`--profile fast` or `balanced`):**
  `"Transcribe all visible text, error codes, URLs, and stack traces verbatim. Note which button/tab is currently focused or disabled."`
- **Before vs After Comparison (2+ `--image` flags):**
  `"Image 1 is BEFORE, Image 2 is AFTER. List every visual difference, whether the target bug is resolved, and any new regressions introduced."`
- **Dense Chart / Diagram Extraction (`--profile deep`):**
  `"Extract all labels, values, and directional edges into a structured Markdown table and node-edge list."`
