# Xplico

[![CI](https://img.shields.io/github/actions/workflow/status/komaksym/xplico/pr.yml?branch=main&label=CI)](https://github.com/komaksym/xplico/actions/workflows/pr.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/komaksym/xplico/blob/main/LICENSE)

<a href="https://github.com/komaksym/xplico/releases/latest/download/xplico-demo-12s.mp4">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/images/xplico-hero-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/images/xplico-hero-light.png">
    <img alt="Xplico review bundle for vllm-project/vllm#71659: interactive page, silent captioned video, and one-page infographic" src="https://raw.githubusercontent.com/komaksym/xplico/main/docs/images/xplico-hero-light.png">
  </picture>
</a>

*Real output for [vllm-project/vllm#71659](https://github.com/vllm-project/vllm/pull/71659): silent captioned video, clickable page, and checked infographic. [Watch the 12-second demo](https://github.com/komaksym/xplico/releases/latest/download/xplico-demo-12s.mp4).*

Xplico turns a pull request into a local captioned video, clickable page, and checked infographic.

**Status:** alpha. Verified on macOS with Python 3.12. Local only: no account, model API key, uploads, or posts.

## Install

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. If `uv` warns that its tool bin is not on `PATH`, run `uv tool update-shell` and open a new terminal.

```sh
REPO="git+https://github.com/komaksym/xplico"
uv tool install --python 3.12 \
  --with-executables-from playwright \
  "xplico[video] @ $REPO"
playwright install chromium
xplico doctor
```

Then choose one agent:

**Codex** (writes `AGENTS.md` here):

```sh
xplico skill install codex --dest "$PWD"
```

**Claude Code** (writes `xplico-explain/SKILL.md` under `~/.claude/skills`):

```sh
xplico skill install claude --dest ~/.claude/skills
```

Other agents: run `xplico skill print`. On Linux use `playwright install --with-deps chromium`; read every `xplico doctor` line.

No agent? Offline smoke test:

```sh
xplico explain --source fixture:shop \
  --voice none --out "$PWD/xplico-smoke"
```

<details>
<summary>Setup details: Linux, system tools, and agent paths</summary>

## Setup

**Codex.** Run `xplico skill install codex --dest "$PWD"` inside the target project folder. It writes or updates `AGENTS.md` with the installed xplico-explain instructions. That path is the project folder, not a skills directory under `~/.codex/skills`.

**Claude Code.** Run `xplico skill install claude --dest ~/.claude/skills`. It creates `xplico-explain/SKILL.md` there with the installed xplico-explain skill. Install Claude Code from [Anthropic's official setup guide](https://code.claude.com/docs/en/setup).

**Other agents.** Gemini, OpenCode, DeepSeek V4.1 Flash (open-weight), Cursor, and local models use `xplico skill print`.

**System requirements:** Python 3.12, `git`, `ffmpeg`/`ffprobe`, and `tesseract` on `PATH`; Windows is untested. Public GitHub pull requests need no token. Set `GITHUB_TOKEN` only for private repositories or higher rate limits. It is never used for model access.

</details>

## Quick start

Let your agent set it up: point it at this repository or `README.md` and say: "Set up Xplico using this README."

Open your project in Codex CLI or Claude Code and paste this prompt, replacing the PR URL:

```text
Use the installed xplico-explain instructions
to explain this pull request:
https://github.com/marshmallow-code/webargs/pull/832

Render all three local files: video.mp4,
page.html, and infographic.png. Complete
the independent review and post nothing.
```

Codex reads the installed xplico-explain instructions from `AGENTS.md`; Claude Code uses the installed xplico-explain skill. Other agents use `xplico skill print`.

<details>
<summary>Agent access and plans</summary>

**Agent access:** Xplico itself is a local CLI with no account, sign-in, model API key, or provider subscription. Your coding agent is separate and uses its own provider account:

- **Codex CLI:** [OpenAI's Codex pricing](https://developers.openai.com/codex/pricing) lists Codex CLI for ChatGPT Plus, Pro, Business, Enterprise, and Edu plans. You can also sign in with an [OpenAI API key](https://developers.openai.com/codex/auth) billed separately at API rates. Free and Go ChatGPT plans do not list Codex CLI access, and a ChatGPT chat-app account alone does not grant it.
- **Claude Code:** [Anthropic's setup guide](https://code.claude.com/docs/en/setup) and [authentication docs](https://code.claude.com/docs/en/authentication) require Claude Pro, Max, Ultra, Team, or Enterprise, a Claude Console account, or a supported cloud provider. The free claude.ai plan does not include Claude Code. A claude.ai chat-app account alone does not grant Claude Code access, and subscription and Console/API billing are separate.

</details>

## Worked example: marshmallow-code/webargs#832

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/worked-example-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/worked-example-light.jpg">
  <img alt="Real Xplico run for marshmallow-code/webargs#832: clickable page, captioned video frame, and infographic" src="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/worked-example-light.jpg">
</picture>

Full size: [Light](https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/worked-example-light.jpg) · [Dark](https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/worked-example-dark.jpg)

The real pull request [marshmallow-code/webargs#832](https://github.com/marshmallow-code/webargs/pull/832) adds `empty_value` to `DelimitedList` and `DelimitedTuple`:

```text
setting: empty_value = 0
input:   "1,,3"
output:  [1, 0, 3]  (DelimitedList)
         (1, 0, 3)  (DelimitedTuple)
```

Xplico rendered all three from the captured diff.

<details>
<summary>Citations, capture command, and provenance</summary>

The checked storyboard quotes `src/webargs/fields.py:85` and the new tests at `tests/test_core.py:1119`, `tests/test_core.py:1133`, and `tests/test_core.py:1139`. Another test sets `empty_value = missing` with `load_default` to fill an empty item. Xplico verified every quote and rendered a 32-second silent captioned video, a clickable page, and a local infographic.

```sh
xplico explain --source https://github.com/marshmallow-code/webargs/pull/832 \
  --voice none --out "$PWD/xplico-run"
```

</details>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/workflow-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/workflow-light.jpg">
  <img alt="How Xplico works: capture a pull request, write a cited storyboard, check and render video, page, and infographic, then audit" src="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/workflow-light.jpg">
</picture>

Capture once. Your agent writes the storyboard; Xplico checks and renders; an independent reviewer audits before handoff.

## What is checked, what you judge

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/verification-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/verification-light.jpg">
  <img alt="Checked or judged? Xplico checks cited lines, exact substrings, symbols and edges, and numeric assertions; you judge prose truth, missing context, arrow direction, and narration fit" src="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/verification-light.jpg">
</picture>

`xplico board check` verifies cited lines, exact substrings, symbols and edges, cues, and numeric assertions; the infographic gate checks OCR text and ink. **Checks do not prove prose is true.** A cited line can support a wrong interpretation, static analysis can miss dynamic calls, or an arrow can point backwards. Judge truth, context, and omissions yourself; a fresh independent reviewer audits before handoff.

<details>
<summary>Manual PR run and output files</summary>

## Explain your own PR

1. Capture the pull request map without a board:

   ```sh
   xplico explain --source https://github.com/marshmallow-code/webargs/pull/832 \
     --voice none --out "$PWD/xplico-run"
   ```

   The printed `out` value is the PR folder; use it as `<OUT_DIR>` below. The printed `map` path is `<OUT_DIR>/map.json`.

2. Install the agent instructions or skill using the command in [Install](https://github.com/komaksym/xplico/blob/main/README.md#install), then start your agent in the target project folder. Use `xplico skill print` for any other agent or model. Use the [Quick start prompt](https://github.com/komaksym/xplico/blob/main/README.md#quick-start) with the pull request URL, or ask the agent to follow the installed xplico-explain instructions with `<OUT_DIR>` and the render command:

   ```sh
   xplico explain --source https://github.com/marshmallow-code/webargs/pull/832 \
     --map <OUT_DIR>/map.json --board <OUT_DIR>/board.json \
     --infographic local --voice none --out "$PWD/xplico-run"
   ```

   Ask the agent to run `xplico board check` until it passes, run `xplico board coverage` to report omitted files and changed lines, and report the exact paths of `video.mp4`, `page.html`, and `infographic.png`. Keep `--voice none` so the video stays silent unless you explicitly request narration. After a voice backend is available, `--voice kokoro` or `--voice say` can replace `--voice none` on request. New renders and previews use the Stripe Editorial look by default; pass `--look sorting` or `--look dark` to choose an earlier look.

## Output files and supporting evidence

| Artifact | File | What it is |
| --- | --- | --- |
| Explainer video | `video.mp4` | Narrated or silent captioned visual walkthrough of the pull request. |
| Clickable page | `page.html` | Scene-by-scene page that plays narration from `video.mp4`, opens source hunks pinned to the captured commits, and displays the infographic. |
| Gated infographic | `infographic.png` | Locally drawn or supplied diagram checked by OCR and connecting-ink gates against `infographic/brief.json`. |

Keep `video.mp4`, `page.html`, and `infographic.png` in the same output folder. A complete board render also writes `map.json`, `board.json`, `run.json`, `comment.md`, `infographic/brief.json`, `infographic/check.json`, `infographic/prompt.md`, `review-request.json`, and `review.json`. A boardless run writes `map.json`, `comment.md`, `run.json`, and `infographic/brief.json`, `infographic/check.json`, and `infographic/prompt.md`; it does not write `video.mp4`, `page.html`, or `infographic.png`.

</details>

<details>
<summary>Review gates and checker limits</summary>

## Review gates before handoff

**Per-scene `review_question`.** With `--infographic local`, every source scene reached by the review must include a `review_question` about observable behavior. The question must end with `?`, contain at least three words, and not begin with `Verify`, `Trace`, or `Inspect`; a filename or symbol alone is not enough. A top-level `review_question` alone is not enough. Missing or invalid scene questions fail the local render with the scene and file named. Run `xplico board guide` for the board schema.

**Separate `xplico audit` approval.** A complete board render creates `review-request.json` and a pending `review.json`; the explain JSON reports `"independent_review": "pending"` until approval. A passing `board check` or `check_passed: true` in `run.json` does not complete this gate. A fresh independent reviewer in a separate session, different from the board writer and every earlier reviewer of that round, copies `review.json` outside the output folder, preserves `round` and `sha256`, and fills `reviewer`, `status`, `evidence` for `claims`, `omissions`, `links`, `graphics`, and `motion`, and `findings`. Submit and check the result:

```sh
xplico audit "<OUT_DIR>" --submit "<RESPONSE>" --author "<WRITER_SESSION>"
xplico audit "<OUT_DIR>"
```

Both commands must exit 0 with `status: "passed"`. A pass needs a changed `file:line` citation in `claims` and a video time in `motion`, plus specific observations in all five fields. Pending, self-review, a reused reviewer, stale hashes, or changed artifacts fail. On `changes_requested`, fix the board, rerender the output folder, and send the new round to a different reviewer. `xplico audit` records a local verdict only; Xplico still posts nothing.

## What the checker proves and what it does not

- `xplico board check` verifies cited lines, exact substrings, supported symbols and edges, cue references, and explicit numeric assertions. A failed check stops the board render.
- Board checks do not prove that prose is true. Titles, subtitles, and notes can contain unchecked claims, and a valid citation can support a wrong interpretation. Review the narration and frames against the code.
- Parsers cover Python, JavaScript, TypeScript, and TSX. Unsupported languages remain in file counts and diffs with file-level output. Static call analysis can miss dynamic calls or use name-only matches.
- The infographic gate verifies brief text through OCR and connecting ink between required relation pairs. It does not verify arrow direction or arrowheads; inspect the image.

</details>

<details>
<summary>Agent access, models, and optional narration</summary>

## Agents, models, and access paths

Xplico is a local CLI with no account system, sign-in, model API key, or provider subscription. It separates the local tool from the coding agent and model:

| Part | Role | Account and billing |
| --- | --- | --- |
| Xplico CLI (`xplico`) | Captures the pull request, checks `board.json`, and renders local files. It selects no model and makes no LLM calls. | No account, subscription, or model API key. Optional `GITHUB_TOKEN` is only for GitHub access. |
| Coding agent CLI or app | Reads `map.json` and the diff, then writes `board.json` using the installed or printed `xplico-explain` instructions. Codex CLI and Claude Code are end-to-end tested for this MVP; other agents, including OpenCode and Cursor, use `xplico skill print`. | Separate provider account and plan or API billing, configured in the coding agent. |
| Model | The model selected inside that coding agent. DeepSeek V4.1 Flash (open-weight, run via a coding agent such as OpenCode with `xplico skill print`) is end-to-end tested for this MVP; other models are untested. | Xplico does not configure, proxy, or bill models. |
| Chat-app accounts | A ChatGPT or claude.ai chat-app account is not coding-agent CLI access. | Check the provider's official plan and authentication docs for CLI eligibility. |

**Codex CLI (ChatGPT).** Install with [OpenAI's official CLI docs](https://developers.openai.com/codex/cli/). [OpenAI's authentication docs](https://developers.openai.com/codex/auth) describe two local sign-in paths: **Sign in with ChatGPT** on eligible plans, or an OpenAI API key billed separately at API rates. [Codex pricing](https://developers.openai.com/codex/pricing) lists Codex CLI for ChatGPT Plus, Pro, Business, Enterprise, and Edu plans. Free and Go ChatGPT plans do not list Codex CLI access, and API-key usage does not draw from a ChatGPT plan allowance.

**Claude Code.** Install and authenticate with [Anthropic's official setup guide](https://code.claude.com/docs/en/setup) and [authentication docs](https://code.claude.com/docs/en/authentication). Claude Code requires Claude Pro, Max, Ultra, Team, or Enterprise, a Claude Console account, or a supported cloud provider such as Amazon Bedrock, Google Cloud's Agent Platform, or Microsoft Foundry. The free claude.ai plan does not include Claude Code. Subscription and Console/API billing are separate.

**MVP model notes.** Codex (ChatGPT paid plans), Claude Code, and DeepSeek V4.1 Flash (open-weight, via `xplico skill print`) are end-to-end tested for this MVP. Only `claude` and `codex` are `xplico skill install` targets, and there is no `xplico skill install gemini` command. Gemini, Cursor, Antigravity CLI, and local models can run the exact same CLI and `xplico skill print` workflow, but they are untested for this MVP. Stronger tool-use and JSON models work best.

## Optional narration

`--voice none` always works and renders a captioned silent video. The tool install is video-only by default, so keep the video silent unless you explicitly request narration. On macOS, `--voice say` uses `/usr/bin/say`. Kokoro narration requires Python 3.12, the `voice` extra, `en_core_web_sm`, the eSpeak phonemizer runtime, and may download `hexgrad/Kokoro-82M` from Hugging Face on first synthesis. See [voice setup and downloads](https://github.com/komaksym/xplico/blob/main/docs/architecture.md#voice-setup-and-downloads).

To add optional Kokoro narration to an existing `uv tool` install, keep Playwright. On macOS, add the `voice` extra with `--reinstall`:

```sh
uv tool install --reinstall --python 3.12 --with-executables-from playwright \
  "xplico[video,voice] @ git+https://github.com/komaksym/xplico"
```

`[video,voice]` keeps the video extra, and `--with-executables-from playwright` keeps the Playwright CLI in the same tool environment.

On Linux, install the eSpeak phonemizer runtime first (`sudo apt-get install -y espeak-ng`). Then add the `voice` extra to the tool environment with the CPU PyTorch backend. `uv tool install` has no `--torch-backend` flag, so use `uv pip install` to avoid pulling CUDA wheels:

```sh
uv pip install --torch-backend=cpu --python "$(uv tool dir)/xplico/bin/python" \
  "xplico[voice] @ git+https://github.com/komaksym/xplico"
```

Then add the pinned spaCy model to that tool environment without pip:

```sh
MODEL="https://github.com/explosion/spacy-models"
MODEL="$MODEL/releases/download"
NAME="en_core_web_sm-3.8.0"
WHEEL="$MODEL/$NAME/$NAME-py3-none-any.whl"
uv pip install --python \
  "$(uv tool dir)/xplico/bin/python" \
  "en-core-web-sm @ $WHEEL"
```

For a checkout, install the model with `uv sync --extra video --extra voice --group voice-model`. On Linux, install `espeak-ng` first and add the voice extra to `.venv` with `uv pip install --torch-backend=cpu --python .venv/bin/python -e ".[voice]"` after `uv sync --extra video --group voice-model` to avoid CUDA wheels.

</details>

## Documentation

- [Architecture and checker guarantees](https://github.com/komaksym/xplico/blob/main/docs/architecture.md)
- [Bundled xplico-explain skill](https://github.com/komaksym/xplico/blob/main/src/xplico/skill/SKILL.md)
- [System View flight test](https://github.com/komaksym/xplico/blob/main/docs/flight-tests/system-view-swarm-deploy-116/README.md)
- [Release checklist](https://github.com/komaksym/xplico/blob/main/docs/launch/PUBLISH.md)
- [Contributing](https://github.com/komaksym/xplico/blob/main/CONTRIBUTING.md), [Code of Conduct](https://github.com/komaksym/xplico/blob/main/CODE_OF_CONDUCT.md), [Security](https://github.com/komaksym/xplico/blob/main/SECURITY.md), [Changelog](https://github.com/komaksym/xplico/blob/main/CHANGELOG.md)

MIT licensed.
