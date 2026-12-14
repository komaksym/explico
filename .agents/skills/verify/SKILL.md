---
name: verify
description: "Drive PRC's CLI, clickable explanation page, infographic, video. Use after changes to explain, board tools, review state, or skill installation. Capture commands, browser screenshots, and file effects."
---

# Verify PRC

Read [the feature index](features/README.md), then select the recipe matching the changed user path.
PRC's primary interface is its CLI. It writes local browser pages and videos.
Run commands from the repository root. Keep browser work in the background.

## Launch

Use the existing `.venv`, Python 3.12 or newer, and dependencies from `uv.lock`.
If dependencies are missing, run `uv sync --frozen`. Video uses Playwright and Chromium.
Ask before `playwright install chromium`, as required by `docs/internal/START-HERE.md`.
Use the existing project browser cache when its directory exists:

```sh
export PLAYWRIGHT_BROWSERS_PATH="$PWD/artifacts/release/browser-cache"
.venv/bin/python -m prc.cli --help
```

Otherwise use Playwright's installed default cache. Require help output listing `explain`, `board`, `review`, `skill`, `doctor`, and `listen`. `map` is not a public command.
PRC exits after each command. No server or port requires teardown.
For manual recipes, create a disposable directory with `mktemp -d /tmp/prc-verify-XXXXXX` and resolve its canonical path (on macOS, `/private/tmp/...` avoids Leptonica/Tesseract read errors on `/tmp` symlinks).
Set `VERIFY_STORE` to its `store` child. Set `VERIFY_PROOF` to a new directory under `artifacts/verification`.
Use absolute paths for both. Save the scratch path for cleanup.

## Doctor

```sh
.venv/bin/python -m prc.cli doctor
```

For browser recipes, require `chromium ok`. For video recipes, also require `ffmpeg ok`.
`GITHUB_TOKEN unset` is expected for fixtures. Silent video uses `--voice none` and needs no speech model.
Doctor launches and closes a background browser. Inspect its output, not just its exit code.
If package identity is uncertain, run `.venv/bin/python -c 'import prc; print(prc.__file__)'`.
Require this checkout's package before attributing a result to this source.

## Drive

Run `AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio .venv/bin/python scripts/verify_page.py --page <exact page.html> --shots <new proof directory>` with the current generated output.
`scripts/verify_page.py` drives the isolated Vercel `agent-browser` CLI over a local HTTP server with `Range` support, clicking every scene, code hunk, narration control, infographic, and coverage control.
Keep every browser run headless and muted (`AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio`).
Require PASS and inspect each saved screenshot. Verify current output hashes against the report.
Inspect the `#priorities` excerpt and one active `groups` scene screenshot on `#stage` (not only the initial `title` scene). Done when `#priorities` and `#reading` excerpts show syntax highlighting and any numbered `#stage` controls carry a visible legend. Record unexplained bare-number controls as defects and fail the handoff. `vision_review.py` frames include a `groups` scene frame when the board has one.
For other paths, use [the feature map](features/README.md). Every browser check must save a screenshot.
Record a driver limitation if `agent-browser` is unavailable. DOM-only checks do not establish GUI behavior.

## Evidence

The page driver writes report.json and screenshots in the supplied proof directory.
Inspect the screenshots before declaring the feature verified. Manual recipes preserve commands, files, exit codes, and screenshots.
Keep fixture checks local. Avoid public writes and global skill installs.
Report tested and untested entry points. One mapped feature does not prove the whole product.

For infographics, compare `infographic/brief.json` with the captured code evidence.
Source-derived calls must be exact added or removed production calls.
An explicit storyboard-flow selection uses cited group items and their directed fly cues.
Check group titles against the pinned source; receipts alone do not prove semantic prose.
The test-call node counts distinct test callers with added exact calls to a displayed symbol.
Python `Before docs:` and `After docs:` lines are source docstring excerpts, not inferred board behavior.
Go call-to-typed-error mappings require full pinned head source that matches the captured head diff rows.
OCR matching permits only explicit glyph confusions, with no generic edit-distance tolerance.
Require `flat` after passing word checks when no relations exist.
The geometric gate proves connecting ink only. Inspect direction, arrowheads, endpoints, dashes, and extra connectors in the screenshot.
Icons can appear elsewhere on the canvas, away from numerical fact lines and other lines that contain numbers.
Read recognizer and planted-control verdicts from the current output's `listening.json`.
For explainer videos, keep the passing `vision_review.py` record (`verdict: "pass"` after `vision_review.py shoot`, per-shot `note` entries, and `vision_review.py finish`) plus the separate human-lens editorial reviewer pass confirming distinct visual metaphors (rejecting reskinned box-and-arrow slop), 60-second first-time comprehension, narration-to-visual sync, and zero distracting polish defects.
PR explainer provenance comes from `scripts/verify_explainer_provenance.py --strict <exact output directory>` (see Helpers): `prc explain --look sorting --voice kokoro` in System View. Require the JSON receipt to show `diff_scenes == 0`, `system_view == true`, and `waivers == []`.
Keep human pacing, tone, and acceptance pending until the user supplies evidence.

## Cleanup

The page driver closes its browser and local server, including on failure.
Evidence survives cleanup.
Confirm screenshots still exist after exit.
For manual runs, close the browser you started and remove only the saved scratch directory.
Never kill by process name. Keep `VERIFY_PROOF` and earlier release artifacts.

## Helpers

`scripts/verify_page.py` requires the project environment, Vercel `agent-browser`, and cached Chromium.
It exits nonzero when a visible control, code hunk, narration, or screenshot check fails. It uses per-container file attribution when checking syntax highlighting in `#priorities` and `#reading` (preventing false positives on extensionless plain-text files such as `AUTHORS`), fails an unhighlighted code-file excerpt naming the file and section, fails bare-number `.pg-hit` controls with no visible legend, and passes a pure System View board (zero `diff` and zero `list` scenes) without a code-reveal scene.
`scripts/verify_video_audio.py` requires `ffmpeg`.
It prints a JSON loudness receipt on exit 0 and exits 1 when the audio stream is missing or `max_volume_db <= -50.0`.
`scripts/verify_explainer_provenance.py --strict <out-dir>` (or `--out <out-dir>`) proves a PR explainer came from `prc explain --look sorting --voice kokoro` in System View.
It requires `run.json`/`board.json`, `check_passed: true`, the three artifacts, exact `run.json["artifacts"]` SHA-256 and byte receipts, a matching `page.html` look check, a `pass` infographic verdict when recorded, 30.0–120.0s duration, zero `diff` scenes, and `prc.explainer.media.verify_media` decoded video/audio parity against `narration.wav`; it prints a JSON summary and exits non-zero naming each failure.
Every active opt-out flag (`--allow-code-scenes`, `--no-system-view`, `--allow-look`, `--allow-voice`, non-default `--max-seconds`) is recorded in the JSON `waivers` list and needs `--waiver-reason <text>`. `--strict` (alias `--no-waivers`) exits non-zero whenever `waivers` is non-empty, so a waived run never looks identical to a clean System View PASS.
`python3 /Users/koval/.codex/hooks/vision_review.py` (`vision_review.py shoot <video.mp4>`, `note`, `vision_review.py finish`) captures transition strips and content frames and writes a passing review record (`verdict: "pass"`).
Pair it with a separate human-lens editorial reviewer pass (distinct from mechanical QA) before any explainer video handoff to reject reskinned box-and-arrow slop or illegible visual metaphors.
Full package checks remain `bash scripts/verify-release.sh`, with the selected browser cache environment.
The verifier uses unique proof directories and rejects skipped tests.
Use `/maintain-verification-skill` when commands, controls, or feature coverage change.
