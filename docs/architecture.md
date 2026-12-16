# Architecture, Checker Guarantees, and Infographic Gate

This document describes how `explico explain` computes facts, checks agent-authored boards, gates drawn infographics, verifies narration, and configures voice synthesis.

## Storyboard and Output Publication

With a valid board, a passing `--infographic` candidate, and rendering dependencies installed, `explico explain` writes all outputs for a PR into `<out>/<owner>-<repo>-<N>-<head12>/`:

- `video.mp4` — narrated or captioned explainer video
- `page.html` — clickable scene-by-scene page that plays narration from `video.mp4`, opens code hunks on GitHub, and displays `infographic.png`
- `infographic.png` — first candidate drawing that passes the OCR and geometric gates
- `map.json`, `board.json`, `run.json` — captured PR evidence, checked storyboard, and run manifest

`run.json` records `map_source`, board check status, voice backend, media estimates, video duration, and layout warnings. These values do not measure per-step wall time.

Each successful rerun replaces the full generated folder using a short lock and staged directory replacement with rollback. A boardless rerun removes earlier video and page files. Handled rendering failures preserve the prior successful folder. Keep `video.mp4`, `page.html`, and `infographic.png` together in one folder.

`explico` writes local files only. It does not post GitHub comments, upload videos, or push to repositories.

## Agent Board Authoring Workflow

`explico explain` does not call an LLM. Your coding agent reads `map.json` and the diff, selects evidence, and writes `board.json` using the bundled [explico-explain skill](../src/explico/skill/SKILL.md).

Install the skill for your agent (the installer asks before writing to default paths; pass `--dest` for a custom folder):

```sh
explico skill install claude   # default: ~/.claude/skills/explico-explain/SKILL.md
explico skill install codex    # default: appends a section to ./AGENTS.md
```

Board authoring commands:

```sh
explico explain --source https://github.com/<owner>/<repo>/pull/<N> --voice none
explico board guide
explico board show --map map.json
explico board find --map map.json "symbol_or_text"
explico board check board.json --map map.json
explico board coverage board.json --map map.json
```

`--map` uses a stored capture and skips live GitHub acquisition (`map_source: stored`, `live_head_sha: null`, `stored_head_sha` preserved). For offline full-file syntax highlighting, pass `--git-dir` pointing to a bare repository containing the captured base and head commits.

## What the Checker Proves

`explico` computes symbols, call relationships, diff rows, and statistics from captured code and provider data:

- **Parsers:** Python, JavaScript, TypeScript, and TSX via tree-sitter. Unsupported languages (such as Go) remain in file counts and diffs, and summaries note missing symbol analysis.
- **Static calls:** Static call analysis can miss dynamic calls or fall back to name-only matches. Direct test evidence requires an exact live call from a test symbol; removed calls and name-only matches do not qualify.
- **Unified totals:** Card, comment, and map totals share one calculation after reconciling stored maps once. `tests_touched` counts changed test files (including `e2e_*` and browser test folders), not individual test functions.
- **Risk rules:** Dependency lockfiles and patches trigger sensitivity warnings. External-call warnings apply to production code and automation scripts, excluding tests, diagnostics, and docs.
- **Board checks:** `explico board check` verifies cited lines, exact substrings, supported symbols and edges, cue references, and explicit numeric assertions. A failed check halts rendering.

**Limits:** Board checks do not prove prose truth. Titles, subtitles, and notes can still make unchecked claims or misinterpret valid citations. `explico board coverage` reports omitted files and symbols, not explanation quality.

## Infographic Brief and OCR / Geometric Gate

Successful board runs require a passing `--infographic` candidate. Every `explain` run writes `infographic/brief.json`, which defines the exact text lines a drawing may show: headline, node lines, legend, computed facts, look-first rows, risky rows, test verdict, and the disclosure `"Infographic drawn by AI. Words from explico."`.

- **Node lines:** Up to three exact added or removed production calls, plus an optional node counting distinct test callers with added exact calls. When unavailable, `explico` can extract Go call-to-typed-error mappings from complete pinned head files, and Python docstring deltas (`Before docs:` / `After docs:`) from complete pinned base and head files.
- **Relations:** `relations` lists node pairs that must be connected by arrows. Briefs with relations start with three fact chips; briefs without relations start with six.
- **OCR check:** `explico` runs `tesseract` in four modes on an unchanged copy of each candidate; all four must succeed. Every brief line must be covered, with no unexcused foreign word at confidence >= 70. Matching uses no generic edit-distance tolerance (only explicit `I`/`l` prose and `I`/`l`/`1`, `O`/`0` alphanumeric confusions; code tokens and pure numbers match strictly after punctuation/case normalization).
- **Geometric check:** `explico` decodes candidate pixels with `ffmpeg` and verifies connecting ink between every required relation pair. A candidate that passes OCR but lacks connecting ink returns `flat`. The gate proves connecting ink only — not arrow direction, arrowheads, or dashed styling.
- **Outputs:** Pass one or more `--infographic` flags in order. The first passing candidate becomes `infographic.png`. `infographic/check.json` records per-candidate verdicts, missing lines, foreign words, reading modes, relation checks, and exact PNG hashes. If no candidate passes, `explain` exits `2` and preserves any prior successful output.

## Narration Verification (`explico listen`)

Verify that rendered narration pronounces every code name clearly:

```sh
explico listen artifacts/explain/<run>
```

`explico listen` transcribes `video.mp4` using Parakeet via Muesli (`muesli-cli`) when installed, or Whisper base (`openai-whisper`). It first calibrates the recognizer on planted clear and garbled controls in the run's own voice, then writes `listening.json`. It exits `1` if any code name is under-heard, inconclusive, or fails control checks.

## Voice Setup and Downloads

`--voice auto` selects backends in order: `kokoro`, macOS `say`, then `none`. Use `--voice none` for silent renders with estimated timing and zero Kokoro imports.

### Optional Kokoro Voice Setup (Python 3.12 only)

Kokoro narration requires Python 3.12 (`<3.13`), PyTorch, spaCy, the `en_core_web_sm` model, and the eSpeak phonemizer runtime. First synthesis downloads `hexgrad/Kokoro-82M` from Hugging Face.

From a local checkout:

```sh
uv sync --python 3.12 --extra video --extra voice --group voice-model
uv run playwright install chromium
uv run explico doctor
```

From a built wheel, install the `voice` extra on Python 3.12 and run `python -m spacy download en_core_web_sm` in the same environment.

On macOS, Kokoro defaults to Homebrew eSpeak paths. For custom installations, set `ESPEAK_DATA_PATH` and `PHONEMIZER_ESPEAK_LIBRARY`.

## Other Commands

- `explico brief` — computes a text brief for a PR.
- `explico review`, `explico status`, `explico decide` — earlier review and freshness workflow commands.
- `explico explain` without `--board` — captures `map.json`, a comment draft, and `run.json` without rendering video or `page.html`.

Run `explico --help` or `explico <command> --help` for full flags.
