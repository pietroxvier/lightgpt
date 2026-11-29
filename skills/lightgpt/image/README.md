# LightGPT Image & GIF Branch

End-to-end visual production workflow over the local **LightGPT proxy** (`http://127.0.0.1:4035`), with automatic download, byte/dimension/frame-count validation, multi-turn thread continuity, mandatory native-vision QA, and thread hygiene.

- **CLI helper (stdlib-only Python 3.10+):** [scripts/lightgpt_img.py](./scripts/lightgpt_img.py)
- **Prompt craft & domain recipes:** [prompt-engineering.md](./prompt-engineering.md)
- **Static photo → Animated GIF playbook:** [gif-animation.md](./gif-animation.md)
- **Failure recovery & edge cases:** [troubleshooting.md](./troubleshooting.md)

---

## Step 1 — Preflight Health Check

```powershell
python "<skill-dir>/image/scripts/lightgpt_img.py" health
```

---

## Step 2 — Choose Model, Reasoning & Thread Mode

Use **ChatGPT-only** slugs (never `-wm` work models). Flagship default is **`gpt-6-2-thinking` with `--reasoning high`**.

| Goal | `--model` | `--reasoning` | Thread Mode |
| --- | --- | --- | --- |
| **Best quality / final assets / UI / text / multi-ref (Default)** | `gpt-6-2-thinking` | `high` *(auto)* | `--cleanup` or `--thread` |
| Balanced thinking / moderate latency | `gpt-6-2-thinking` | `standard` | `--thread` |
| Fast exploration / drafts / thumbnails | `gpt-6-2-instant` | *(auto/omit)* | `--cleanup` |
| Fallback if `gpt-6-2*` is unavailable | `gpt-6-thinking` / `gpt-5-6-thinking` | `high` | `--cleanup` or `--thread` |

---

## Step 3 — Generate, Edit, or Animate

### Single-shot image (flagship defaults + auto-cleanup)
```powershell
python "<skill-dir>/image/scripts/lightgpt_img.py" generate `
  --prompt "Generate an image: ..." `
  --out "<output-path.png>" `
  --cleanup
```

### Reference-guided / iterative edit (same `--thread`)
```powershell
python "<skill-dir>/image/scripts/lightgpt_img.py" generate `
  --model gpt-6-2-thinking --reasoning high `
  --ref "<reference.png>" `
  --prompt "Generate an image: ..." `
  --out "<v1.png>" `
  --thread "<workdir>/thread.json"
```

### Static Photo → Animated GIF
Read [gif-animation.md](./gif-animation.md) and apply the **4-Lock Consistency Framework** (Camera Lock, Identity & Background Lock, Isolated Micro-Motion of 1–2 elements, Seamless Loop Hook). Use Route A (native GIF) or Route B (`3x2` grid + `slice-gif`).

---

## Step 4 — Mandatory Visual QA & Cleanup

1. Inspect every downloaded image/GIF with your native vision tool (`read_file` / `Read`) against the 5-point rubric in [prompt-engineering.md](./prompt-engineering.md) / [gif-animation.md](./gif-animation.md).
2. Clean up `--thread` state when done:
   ```powershell
   python "<skill-dir>/image/scripts/lightgpt_img.py" delete-thread `
     --thread "<workdir>/thread.json" --remove-state-file
   ```
