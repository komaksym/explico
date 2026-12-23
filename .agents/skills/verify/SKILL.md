---
name: verify
description: "Drive Xplico's CLI, clickable explanation page, infographic, video. Use after changes to explain, board, skill install/print, doctor, listen, audit, or --version. Capture commands, browser screenshots, and file effects."
---

# Verify Xplico

Read [the feature index](features/README.md) and run the recipe for the changed user path.
Run commands from the repository root. Keep browser work headless and muted only (`AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio`).

## Launch

Use Python 3.12 only and the activated `.venv`:

- `.python-version` pins 3.12; `pyproject.toml` requires `>=3.12,<3.13`. Do not drive with system Python 3.13.
- Preserve a valid `PLAYWRIGHT_BROWSERS_PATH`. Fall back to `$PWD/artifacts/release/browser-cache` only when it is unset or invalid and that cache directory exists:

```sh
source .venv/bin/activate
export AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio
if [ -z "${PLAYWRIGHT_BROWSERS_PATH:-}" ] || [ ! -d "$PLAYWRIGHT_BROWSERS_PATH" ]; then
  if [ -d "$PWD/artifacts/release/browser-cache" ]; then
    export PLAYWRIGHT_BROWSERS_PATH="$PWD/artifacts/release/browser-cache"
  fi
fi
.venv/bin/python -m xplico.cli --help
.venv/bin/python -m xplico.cli --version
```

Require help output listing `--version`, `explain`, `board`, `skill`, `doctor`, `listen`, and `audit`; `skill --help` lists `print` and `install`. `xplico --version` exits 0 and prints `xplico <project.version>` from `pyproject.toml` (currently `xplico 0.3.1`). Xplico exits after each command; no server requires teardown.

## Doctor

Before each drive, run `.venv/bin/python -m xplico.cli doctor` and read the printed status on every line.

- `xplico doctor` exits 0 even when a printed line says `missing` (for example, Kokoro missing). Exit 0 proves nothing; the printed status is the gate.
- Require `python 3.12.x ok`, `ffmpeg ok`, `chromium ok`, and `tesseract ... ok` for infographic drives.
- Base tool install is `xplico[video]`: render captioned silent video with `--voice none` unless narration is explicitly requested. Kokoro narration is optional.
- Require `kokoro ok` on the `voice` line before any `--voice kokoro` drive. If it says missing, add the optional `voice` extra before the pinned spaCy model and re-run doctor: in a checkout on macOS use `uv sync --extra video --extra voice --group voice-model`; on Linux install `espeak-ng` (`sudo apt-get install -y espeak-ng`), run `uv sync --extra video --group voice-model`, then `uv pip install --torch-backend=cpu --python .venv/bin/python -e ".[voice]"`; for an installed tool on Linux use `uv pip install --torch-backend=cpu --python "$(uv tool dir)/xplico/bin/python" "xplico[voice] @ git+https://github.com/komaksym/xplico"`, or on macOS reinstall with `uv tool install --reinstall --python 3.12 --with-executables-from playwright "xplico[video,voice] @ git+https://github.com/komaksym/xplico"` (keeps the video extra and Playwright CLI). Then install the pinned spaCy model in the tool environment with `uv pip install --python "$(uv tool dir)/xplico/bin/python" "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"`.
- `GITHUB_TOKEN set|unset` is informational only; doctor never prints the token.

## Drive

Run the real CLI entry point (`xplico --version`, `xplico skill print`, `xplico explain`, `xplico board`, `xplico skill install`, `xplico doctor`, `xplico listen`, `xplico audit`) and exercise generated pages in headless muted Playwright. Never bypass `xplico explain` with standalone scripts.

For `xplico explain`, `--out <OUT>` is the output root. The JSON stdout `out` field is the slug path, `<OUT>/<owner>-<repo>-<number>-<head12>/`; pass that slug path to every later check.

## Evidence

Capture exact commands, exit codes, printed warnings, and output files. Retain the evidence (logs, JSON receipts, screenshots, `run.json`) until handoff is recorded; clean only disposable scratch files created for the run.

- For `xplico explain` video/page handoffs, run `scripts/verify_explainer_provenance.py --strict <JSON-OUT>` on the slug path from JSON `out` to verify `xplico explain --look stripe-editorial --voice kokoro`, System View (`diff_scenes == 0`, `system_view == true`), actual video duration 30–120s (30.0–120.0s), `check_passed: true`, nonempty `video.mp4`/`page.html`/`infographic.png`, and empty `waivers` (`[]`). Also require `infographic/check.json` `verdict: "pass"` with empty `failed_modes` for every candidate, including nested absolute or `--infographic local` paths.
- Run `scripts/verify_video_audio.py <JSON-OUT>/video.mp4` to confirm real audible narration (not silent `--voice none`; the loudness check rejects silent AAC by design).
- Run `scripts/verify_page.py --page <JSON-OUT>/page.html --shots <SHOTS>` to inspect `#priorities`, `#reading`, `groups`, syntax highlighting, and reject unexplained bare-number cards.
- Run `scripts/app_states.py` separately, first without capture and then with capture: `scripts/app_states.py <OUT>` and `scripts/app_states.py <OUT> --capture`.
- Run `xplico listen <JSON-OUT>` and require `passed: true`. Treat `"independent_review": "pending"` in the explain JSON as blocking; submit a fresh independent review with distinct author and reviewer (no self-approval) via `xplico audit`, then re-check with `xplico audit <JSON-OUT>`.
- Before any human-facing video handoff, run `/Users/koval/.codex/hooks/vision_review.py shoot <JSON-OUT>/video.mp4` (`vision_review.py shoot`), inspect the contact sheets, record a `note` on every transition strip and content frame with `vision_review.py note <RECORD> <N> ok "<note>"`, invoke a fresh human-lens editorial reviewer to reject box-and-arrow slop, and close with `vision_review.py finish <RECORD>`.

## Cleanup

Retain evidence logs, JSON receipts, and screenshots. Delete only disposable scratch (temporary install destinations, duplicate preview copies, `.explain-*` staging) after the evidence is copied or recorded. Finish with `git status --short` showing only the intended `.agents/skills/verify/` changes.

## Helpers

- `scripts/verify_explainer_provenance.py` — enforces `xplico explain` provenance (`stripe-editorial`, `kokoro`, System View, `--strict`, `waivers`).
- `scripts/verify_video_audio.py` — verifies audible AAC narration track.
- `scripts/verify_page.py` — checks `--page` / `--shots`, `#priorities`, `#reading`, syntax highlighting, `groups`, and bare-number rules.
- `scripts/app_states.py` — exercises interactive page states; positional `OUT`, with `--capture` only on the separate capture run.
- `xplico doctor` — printed per-tool status; exits 0 even when Kokoro is missing, so read the lines.
- `xplico listen` — speech-recognizer check that narration code names are heard; writes `listening.json`.
- `xplico audit` — submit/check the fresh independent review (`--submit` with `--author`); pending or self-review never passes.
- `/Users/koval/.codex/hooks/vision_review.py` — `vision_review.py shoot`, `vision_review.py note <RECORD> <N> ok "<note>"`, and `vision_review.py finish <RECORD>` frame contact sheets paired with the human-lens editorial reviewer to catch box-and-arrow slop.
