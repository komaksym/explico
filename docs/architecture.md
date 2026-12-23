# Architecture, Checker Guarantees, and Infographic Gate

This document describes how `xplico explain` computes facts, checks agent-authored boards, gates drawn infographics, verifies narration, and configures voice synthesis.

## Storyboard and Output Publication

With a valid board, a passing `--infographic` candidate, and rendering dependencies installed, `xplico explain` writes all outputs for a PR into `<out>/<owner>-<repo>-<N>-<head12>/`:

- `video.mp4` — narrated or captioned explainer video
- `page.html` — clickable scene-by-scene page that plays narration from `video.mp4`, opens code hunks on GitHub, and displays `infographic.png`
- `infographic.png` — first candidate drawing that passes the OCR and geometric gates
- `map.json`, `board.json`, `run.json` — captured PR evidence, checked storyboard, and run manifest

`run.json` records `map_source`, board check status, voice backend, media estimates, video duration, and layout warnings. These values do not measure per-step wall time.

Each successful rerun replaces the full generated folder using a short lock and staged directory replacement with rollback. A boardless rerun removes earlier video and page files. Handled rendering failures preserve the prior successful folder. Keep `video.mp4`, `page.html`, and `infographic.png` together in one folder.

`xplico` writes local files only. It does not post GitHub comments, upload videos, or push to repositories.

## Agent Board Authoring Workflow

`xplico explain` does not call an LLM. Your coding agent reads `map.json` and the diff, selects evidence, and writes `board.json` using the bundled [xplico-explain skill](../src/xplico/skill/SKILL.md).

Install the skill for your agent. The installer asks before writing to default paths; pass `--dest` explicitly for unattended setup. Claude and Codex use different destination kinds:

```sh
# Claude Code: --dest is a skills directory; writes ~/.claude/skills/xplico-explain/SKILL.md
xplico skill install claude --dest ~/.claude/skills

# Codex CLI: run inside the target project; --dest is that project folder and writes ./AGENTS.md
xplico skill install codex --dest "$PWD"
```

For Codex, `--dest` is the target project folder, not a skills directory. The installer writes or updates `AGENTS.md` there with an `xplico-explain` section. Do not pass `~/.codex/skills`; that would create `~/.codex/skills/AGENTS.md`, which is not the project instruction file Codex reads.

Board authoring commands:

```sh
xplico explain --source https://github.com/<owner>/<repo>/pull/<N> --voice none
xplico board guide
xplico board show --map map.json
xplico board find --map map.json "symbol_or_text"
xplico board check board.json --map map.json
xplico board coverage board.json --map map.json
```

`--map` uses a stored capture and skips live GitHub acquisition (`map_source: stored`, `live_head_sha: null`, `stored_head_sha` preserved). For offline full-file syntax highlighting, pass `--git-dir` pointing to a bare repository containing the captured base and head commits.

### Coding-agent access, models, and billing

Xplico is a local CLI with no account system, sign-in, model API key, or provider subscription. It writes local files only. The coding agent is separate: it uses its own provider account and model, reads `map.json` and the diff, and writes `board.json`. `GITHUB_TOKEN` is optional and only authenticates GitHub reads for private repositories or higher API rate limits; it is not a model credential. A ChatGPT or claude.ai chat-app account alone is not coding-agent CLI access.

- **Claude Code (verified Xplico installer target):** install and authenticate using [Anthropic's official setup](https://code.claude.com/docs/en/setup) and [authentication docs](https://code.claude.com/docs/en/authentication). Anthropic requires Claude Pro, Max, Ultra, Team, or Enterprise, a Claude Console account, or a supported cloud provider such as Amazon Bedrock, Google Cloud's Agent Platform, or Microsoft Foundry. The free claude.ai plan does not include Claude Code. Subscription and Console/API billing are separate. Then run `xplico skill install claude --dest ~/.claude/skills`.
- **Codex CLI (verified Xplico installer target):** install and authenticate using [OpenAI's official CLI docs](https://developers.openai.com/codex/cli/), [authentication docs](https://developers.openai.com/codex/auth), and [Codex pricing](https://developers.openai.com/codex/pricing). OpenAI documents two local sign-in paths: Sign in with ChatGPT on eligible plans, or an OpenAI API key billed separately at API rates. Codex pricing lists Codex CLI for ChatGPT Plus, Pro, Business, Enterprise, and Edu plans. Free and Go ChatGPT plans do not list Codex CLI access. A ChatGPT plan does not provide an API key or API credit. Then run `xplico skill install codex --dest "$PWD"` in the target project.
- **Gemini CLI and Antigravity CLI (untested; no Xplico installer):** `xplico skill install` accepts only `claude` and `codex`. Xplico tests neither Gemini CLI nor Antigravity CLI.
- **DeepSeek V4.1 Flash (end-to-end tested for this MVP via `xplico skill print`):** open-weight model tested through a coding agent such as OpenCode using `xplico skill print`. There is no `xplico skill install` target for DeepSeek.
- **Other agents and models:** Gemini, Cursor, and local models can run the exact same CLI and `xplico skill print` workflow, but they are untested for this MVP. Do not describe them as supported without running and recording a verification.

### Independent review and per-scene questions

A complete board render writes `review-request.json` and a pending `review.json`; the CLI output includes `"independent_review": "pending"`. A passing `board check` or `check_passed: true` in `run.json` does not close this gate. A fresh independent reviewer in a separate session, different from the board writer and every earlier reviewer of the round, copies `review.json` outside the output folder, preserves `round` and `sha256`, and fills `reviewer`, `status`, `evidence` (for `claims`, `omissions`, `links`, `graphics`, and `motion`), and `findings`. Submit with the writer's session ID, then check the verdict:

```sh
xplico audit "$out" --submit "$response" --author "$writer_session"
xplico audit "$out"
```

Both commands must exit 0 with `status: passed`. A passing `claims` field cites a changed `file:line` from `map.json`, and `motion` cites video time. Pending, self-review, reused reviewers, stale hashes, and changed artifacts fail. On `changes_requested`, fix the board, rerender, and use a new reviewer.

With `--infographic local`, every source scene reached by the review must define a `review_question` about observable behavior. The question must end with `?`, contain at least three words, and not start with `Verify`, `Trace`, or `Inspect`; a top-level question alone is not enough. A missing or invalid scene question fails local generation and names the scene and file.

## What the Checker Proves

`xplico` computes symbols, call relationships, diff rows, and statistics from captured code and provider data:

- **Parsers:** Python, JavaScript, TypeScript, and TSX via tree-sitter. Unsupported languages (such as Go) remain in file counts and diffs, and summaries note missing symbol analysis.
- **Static calls:** Static call analysis can miss dynamic calls or fall back to name-only matches. Direct test evidence requires an exact live call from a test symbol; removed calls and name-only matches do not qualify.
- **Unified totals:** Card, comment, and map totals share one calculation after reconciling stored maps once. `tests_touched` counts changed test files (including `e2e_*` and browser test folders), not individual test functions.
- **Risk rules:** Dependency lockfiles and patches trigger sensitivity warnings. External-call warnings apply to production code and automation scripts, excluding tests, diagnostics, and docs.
- **Board checks:** `xplico board check` verifies cited lines, exact substrings, supported symbols and edges, cue references, and explicit numeric assertions. A failed check halts rendering.

**Limits:** Board checks do not prove prose truth. Titles, subtitles, and notes can still make unchecked claims or misinterpret valid citations. `xplico board coverage` reports omitted files and symbols, not explanation quality.

## Infographic Brief and OCR / Geometric Gate

Successful board runs require a passing `--infographic` candidate. Every `explain` run writes `infographic/brief.json`, which defines the exact text lines a drawing may show: headline, node lines, legend, computed facts, look-first rows, risky rows, test verdict, and the disclosure `"Infographic drawn by AI. Words from Xplico."`.

- **Node lines:** Up to three exact added or removed production calls, plus an optional node counting distinct test callers with added exact calls. When unavailable, `xplico` can extract Go call-to-typed-error mappings from complete pinned head files, and Python docstring deltas (`Before docs:` / `After docs:`) from complete pinned base and head files.
- **Relations:** `relations` lists node pairs that must be connected by arrows. Briefs with relations start with three fact chips; briefs without relations start with six.
- **OCR check:** `xplico` runs `tesseract` in four modes on an unchanged copy of each candidate; all four must succeed. Every brief line must be covered, with no unexcused foreign word at confidence >= 70. Matching uses no generic edit-distance tolerance (only explicit `I`/`l` prose and `I`/`l`/`1`, `O`/`0` alphanumeric confusions; code tokens and pure numbers match strictly after punctuation/case normalization).
- **Geometric check:** `xplico` decodes candidate pixels with `ffmpeg` and verifies connecting ink between every required relation pair. A candidate that passes OCR but lacks connecting ink returns `flat`. The gate proves connecting ink only — not arrow direction, arrowheads, or dashed styling.
- **Outputs:** Pass one or more `--infographic` flags in order. The first passing candidate becomes `infographic.png`. `infographic/check.json` records per-candidate verdicts, missing lines, foreign words, reading modes, relation checks, and exact PNG hashes. If no candidate passes, `explain` exits `2` and preserves any prior successful output.

## Narration Verification (`xplico listen`)

Verify that rendered narration pronounces every code name clearly:

```sh
xplico listen artifacts/explain/<run>
```

`xplico listen` transcribes `video.mp4` using Parakeet via Muesli (`muesli-cli`) when installed, or Whisper base (`openai-whisper`). It first calibrates the recognizer on planted clear and garbled controls in the run's own voice, then writes `listening.json`. It exits `1` if any code name is under-heard, inconclusive, or fails control checks.

## Voice Setup and Downloads

`--voice auto` selects backends in order: `kokoro`, macOS `say`, then `none`. Use `--voice none` for silent renders with estimated timing and zero Kokoro imports.

### Optional Kokoro Voice Setup (Python 3.12 only)

Kokoro narration requires Python 3.12 (`<3.13`), PyTorch, spaCy, the `en_core_web_sm` model, and the eSpeak phonemizer runtime (`sudo apt-get install -y espeak-ng` on Linux). First synthesis downloads `hexgrad/Kokoro-82M` from Hugging Face. On Linux, avoid CUDA wheels by installing the `voice` extra with `uv pip install --torch-backend=cpu`; `uv tool install` and `uv sync` have no `--torch-backend` flag.

From a local checkout on macOS:

```sh
uv sync --python 3.12 --extra video --extra voice --group voice-model
uv run playwright install chromium
uv run xplico doctor
```

On Linux, install `espeak-ng` first, sync without `--extra voice`, and add the voice extra
with the CPU PyTorch backend so `uv sync` cannot resolve CUDA wheels:

```sh
sudo apt-get install -y espeak-ng
uv sync --python 3.12 --extra video --group voice-model
uv pip install --torch-backend=cpu --python .venv/bin/python -e ".[voice]"
uv run playwright install --with-deps chromium
uv run xplico doctor
```

For a tool install, keep Playwright and include the voice extra. On macOS:

```sh
uv tool install --python 3.12 --with-executables-from playwright \
  "xplico[video,voice] @ git+https://github.com/komaksym/xplico"
uv pip install --python "$(uv tool dir)/xplico/bin/python" \
  "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
playwright install chromium
```

On Linux, install the platform eSpeak data and add the voice extra to the tool environment
with CPU PyTorch:

```sh
sudo apt-get install -y espeak-ng
uv tool install --python 3.12 --with-executables-from playwright \
  "xplico[video] @ git+https://github.com/komaksym/xplico"
uv pip install --torch-backend=cpu --python "$(uv tool dir)/xplico/bin/python" \
  "xplico[voice] @ git+https://github.com/komaksym/xplico"
uv pip install --python "$(uv tool dir)/xplico/bin/python" \
  "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
playwright install --with-deps chromium
```

From a built wheel, install the `voice` extra on Python 3.12, then install the pinned spaCy model into that environment without pip:

```sh
uv pip install --python "$(uv tool dir)/xplico/bin/python" \
  "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
```

Use the environment's interpreter path in place of `"$(uv tool dir)/xplico/bin/python"` for a non-tool virtualenv. The spaCy CLI download helper needs pip or an active virtualenv and fails in a bare `uv venv` or tool environment.

On macOS, Kokoro defaults to Homebrew eSpeak paths. For custom installations, set `ESPEAK_DATA_PATH` and `PHONEMIZER_ESPEAK_LIBRARY`.

## Other Commands

- `xplico explain` without `--board` — captures `map.json`, a comment draft, and `run.json` without rendering video or `page.html`.
- `xplico board` — `guide`, `show`, `find`, `units`, `check`, `coverage`, and `preview` commands for maps and boards.
- `xplico audit` — submit or check the independent review verdict.
- `xplico doctor` — check local dependencies and print recovery commands.
- `xplico listen` — verify narration pronunciation against planted controls.
- `xplico skill install claude|codex` — install the bundled board-writing skill.

Run `xplico --help` or `xplico <command> --help` for full flags.
