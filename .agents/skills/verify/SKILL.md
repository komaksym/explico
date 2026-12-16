---
name: verify
description: "Drive Explico's CLI, clickable explanation page, infographic, video. Use after changes to explain, board tools, or skill installation. Capture commands, browser screenshots, and file effects."
---

# Verify Explico

Read [the feature index](features/README.md) and run the recipe for the changed user path.
Run commands from the repository root and keep browser work headless and muted (`AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio`).

## Launch

Use `.venv` (Python 3.12+) from `uv.lock`. Reuse the cached browser when present:

```sh
export PLAYWRIGHT_BROWSERS_PATH="$PWD/artifacts/release/browser-cache"
.venv/bin/python -m explico.cli --help
```

Require help output listing `explain`, `board`, `skill`, `doctor`, `listen`, and `audit`. Explico exits after each command; no server requires teardown.

## Doctor

Run `.venv/bin/python -m explico.cli doctor` and verify `ffmpeg`, `chromium`, `tesseract`, and `kokoro` (when testing voice).

## Drive

Run the real CLI entry point (`explico explain`, `explico board`, `explico skill install`) and exercise generated pages in headless Playwright. Never bypass `explico explain` with standalone scripts.

## Evidence

Capture exact commands, exit codes, and output files:
- For `explico explain` video/page handoffs, run `scripts/verify_explainer_provenance.py --strict <OUT>/<slug>` to verify `explico explain --look sorting --voice kokoro`, System View (`diff_scenes == 0`), duration <= 120s, and zero unapproved waivers.
- Run `scripts/verify_video_audio.py` to confirm real audible narration (not silent `--voice none`).
- Run `scripts/verify_page.py` to inspect `#priorities`, `#reading`, `groups`, and reject unexplained bare-number cards.
- Before any human-facing video handoff, run `vision_review.py shoot`, inspect the contact sheets, invoke a fresh human-lens editorial reviewer to reject box-and-arrow slop, and close with `vision_review.py finish`.

## Cleanup

Delete temporary `tmp_path` or scratch outputs outside `artifacts/` and confirm `git status` stays clean.

## Helpers

- `scripts/verify_explainer_provenance.py` — enforces `explico explain` provenance (`sorting`, `kokoro`, System View, `--strict`, waivers).
- `scripts/verify_video_audio.py` — verifies audible AAC narration track.
- `scripts/verify_page.py` — checks `#priorities`, `#reading`, syntax highlighting, `groups`, and bare-number rules.
- `scripts/app_states.py` — exercises interactive `page.html` states (`sorting`, `playback`, `damaged`) in headless Chromium.
- `/Users/koval/.codex/hooks/vision_review.py` — `vision_review.py shoot` / `vision_review.py finish` frame contact sheets paired with the human-lens editorial reviewer to catch box-and-arrow slop.
