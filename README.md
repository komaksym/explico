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
<a href="https://github.com/komaksym/xplico/releases/latest/download/xplico-demo-12s.mp4"><img src="https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/demo-12s-preview.jpg" alt="Preview of the 12-second Xplico demo for vllm-project/vllm#71659: flow diagram, page diff overlay, and summary infographic; opens the MP4."></a>

*Real Xplico output for [vllm-project/vllm#71659](https://github.com/vllm-project/vllm/pull/71659): a silent captioned walkthrough, clickable page, and one-page infographic. Either image opens the 12-second demo MP4 from the latest release.*

Xplico turns a GitHub pull request into three local review aids: a captioned explainer video, a clickable page that opens changed code and tests, and a one-page infographic you can share. Your coding agent writes the storyboard from the captured diff. Xplico checks the storyboard's cited lines, exact substrings, supported symbols and edges, cues, and explicit numeric assertions before rendering.

**Status:** alpha. Verified on macOS with Python 3.12. The Xplico CLI runs locally, makes no LLM calls, and needs no account, model API key, or provider subscription. It writes local files only and never posts comments, uploads videos, or pushes repositories.

## Install

```sh
uv tool install --python 3.12 --with-executables-from playwright \
  "xplico[video] @ git+https://github.com/komaksym/xplico"
playwright install chromium
xplico doctor
xplico skill install codex --dest "$PWD"
xplico skill install claude --dest ~/.claude/skills
```

Codex writes `AGENTS.md` in the target project folder; Claude Code writes `xplico-explain/SKILL.md` under its skills directory. On Linux, run `playwright install --with-deps chromium` instead. `xplico doctor` exits 0 even when a required tool is missing, so read every line. For any other agent, run `xplico skill print` to read the exact workflow instructions.

## Quick start

Let your agent set it up. Point your coding agent at this repository or `README.md` and say: "Set up Xplico using this README."

Then open your project folder in Codex CLI or Claude Code and paste this prompt, replacing the example pull request URL with your own:

```text
Use the installed xplico-explain instructions
to explain this pull request:
https://github.com/marshmallow-code/webargs/pull/832

Render all three local files: video.mp4,
page.html, and infographic.png. Complete
the independent review and post nothing.
```

Codex reads the installed xplico-explain instructions from `AGENTS.md`; Claude Code uses the installed xplico-explain skill. Other agents, models, and local setups use `xplico skill print`.

<details>
<summary>Agent access, plan requirements, and tested models</summary>

**Agent access:** Xplico itself is a local CLI with no account, sign-in, model API key, or provider subscription. Your coding agent is separate and uses its own provider account:

- **Codex CLI:** [OpenAI's Codex pricing](https://developers.openai.com/codex/pricing) lists Codex CLI for ChatGPT Plus, Pro, Business, Enterprise, and Edu plans. You can also sign in with an [OpenAI API key](https://developers.openai.com/codex/auth) billed separately at API rates. Free and Go ChatGPT plans do not list Codex CLI access, and a ChatGPT chat-app account alone does not grant it.
- **Claude Code:** [Anthropic's setup guide](https://code.claude.com/docs/en/setup) and [authentication docs](https://code.claude.com/docs/en/authentication) require Claude Pro, Max, Ultra, Team, or Enterprise, a Claude Console account, or a supported cloud provider. The free claude.ai plan does not include Claude Code. A claude.ai chat-app account alone does not grant Claude Code access, and subscription and Console/API billing are separate.

Codex (ChatGPT paid plans), Claude Code, and DeepSeek V4.1 Flash (open-weight, via OpenCode or `xplico skill print`) are end-to-end tested for this MVP. Gemini, Cursor, and local models can run the exact same CLI and `xplico skill print` workflow, but they are untested for this MVP. Stronger tool-use and JSON models work best.

</details>

## Worked example: marshmallow-code/webargs#832

![Real Xplico run for marshmallow-code/webargs#832 showing the clickable page, captioned video frame, and locally drawn infographic](https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/worked-example.jpg)

The real pull request [marshmallow-code/webargs#832](https://github.com/marshmallow-code/webargs/pull/832) adds an `empty_value` attribute to `DelimitedList` and `DelimitedTuple`. With `empty_value = 0`, the input `"1,,3"` parses to `[1, 0, 3]` for a list and `(1, 0, 3)` for a tuple. Another test sets `empty_value = missing` with `load_default` to fill an empty item.

This run starts from the captured diff. The checked storyboard quotes `src/webargs/fields.py:85` and the new tests at `tests/test_core.py:1119`, `tests/test_core.py:1133`, and `tests/test_core.py:1139`. Xplico verifies every quote, renders a 32-second silent captioned video, a clickable page, and a local infographic, and prints the output paths. **Quick result:** it writes `video.mp4`, `page.html`, and `infographic.png` into the printed output folder. Review the page, captions, and limits; do not treat a passed check as proof.

Run the capture step on the same pull request:

```sh
xplico explain --source https://github.com/marshmallow-code/webargs/pull/832 \
  --voice none --out "$PWD/xplico-run"
```

## How it works

![How Xplico works: Capture a pull request, Write storyboard with Agent cites lines and Checked claims, then Check and render Video, Page, Infographic, and Independent audit](https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/workflow.jpg)

Capture the pull request once. Your agent writes a storyboard that cites the diff. Xplico checks the citations and renders the video, page, and infographic. A fresh independent reviewer audits the claims and motion before handoff.

## What is checked, what you judge

![Checked or judged? Xplico checks cited lines, exact substrings, symbols and edges, and numeric assertions. You judge prose truth, missing context, arrow direction, and narration fit](https://raw.githubusercontent.com/komaksym/xplico/main/docs/media/readme/verification.jpg)

**Xplico checks automated facts.** `xplico board check` verifies cited lines, exact substrings, supported symbols and edges, cue references, and explicit numeric assertions. The infographic gate checks brief text through OCR and connecting ink between required relation pairs. Parsers cover Python, JavaScript, TypeScript, and TSX.

**You judge meaning.** Checks do not prove that prose is true: a valid citation can still support a wrong interpretation. The infographic gate does not check arrow direction or arrowheads. Static call analysis can miss dynamic calls or use name-only matches. Review the narration, frames, arrows, and omitted context. A fresh independent reviewer records claims, omissions, links, graphics, and motion before handoff.

<details>
<summary>Advanced details: setup, own-PR commands, outputs, review gates, checker limits, access paths, narration, and evaluation</summary>

## Setup

### Let your agent set it up

Point your coding agent at this repo or `README.md` and say: "Set up Xplico using this README." The agent can follow these rules without hunting for source folders:

1. Install `xplico[video]`, install Chromium, and check `xplico doctor`:

   ```sh
   uv tool install --python 3.12 --with-executables-from playwright \
     "xplico[video] @ git+https://github.com/komaksym/xplico"
   playwright install chromium
   xplico doctor
   ```

   On Linux, run `playwright install --with-deps chromium` instead. `xplico doctor` exits 0 even when a required tool is missing, so read every line.

2. For Claude Code or Codex, run `xplico skill install claude` or `xplico skill install codex`. Add `--dest ~/.claude/skills` for Claude Code or `--dest "$PWD"` for Codex to skip the confirmation prompt in a non-interactive shell.

3. For any other agent or model, including Gemini, OpenCode / DeepSeek, Cursor, and local models, run `xplico skill print` to read the exact workflow instructions. Save that output into the agent's own rules or skills folder if it needs a persistent copy. No folder hunting is needed.

**MVP model notes:** Codex (ChatGPT paid plans), Claude Code, and DeepSeek V4.1 Flash (open-weight, via `xplico skill print`) are end-to-end tested for this MVP. Gemini, Cursor, and local models can run the exact same CLI and `xplico skill print` workflow, but they are untested for this MVP. Stronger tool-use and JSON models work best.

### Install Xplico

Install Xplico from GitHub with [`uv`](https://docs.astral.sh/uv/):

```sh
uv tool install --python 3.12 --with-executables-from playwright \
  "xplico[video] @ git+https://github.com/komaksym/xplico"
playwright install chromium
xplico doctor
```

On Linux, install Chromium's system libraries with `playwright install --with-deps chromium` instead of `playwright install chromium`. If `uv` warns that its tool bin directory is not on `PATH`, run `uv tool update-shell`, open a new terminal, and rerun `xplico doctor`. `doctor` exits 0 even when a required tool is missing, so read every line.

**System requirements:** Python 3.12 (the package pins `>=3.12,<3.13`), `git`, `ffmpeg`/`ffprobe`, and `tesseract` on `PATH`. On macOS, install the system tools with `brew install uv ffmpeg tesseract` and use `uv`'s official installer if `uv` is not present. On Ubuntu or Debian, install `uv` from its official guide and run `sudo apt update && sudo apt install -y git ffmpeg tesseract-ocr`. Windows is untested.

Public GitHub pull requests need no token. Set `GITHUB_TOKEN` only for private repositories or higher GitHub API rate limits. It is never used for model access.

### Install the agent skill

**Codex.** Run this inside the target project folder. `--dest` is that project folder, and the installer writes or updates `AGENTS.md` there:

```sh
xplico skill install codex --dest "$PWD"
```

That writes or updates `$PWD/AGENTS.md` with the installed xplico-explain instructions. It is not a skills directory. For Codex, `AGENTS.md` is the project instruction file, not a file installed under `~/.codex/skills`. Install Codex CLI from [OpenAI's official CLI docs](https://developers.openai.com/codex/cli/).

**Claude Code.** `--dest` is a skills directory. The installer creates `xplico-explain/SKILL.md` inside it:

```sh
xplico skill install claude --dest ~/.claude/skills
```

That writes the installed xplico-explain skill to `~/.claude/skills/xplico-explain/SKILL.md`. Install Claude Code from [Anthropic's official setup guide](https://code.claude.com/docs/en/setup) and sign in before running `claude`.

## First successful run

After installing, run the built-in offline fixture. It needs no GitHub token, network request, or coding agent:

```sh
xplico explain --source fixture:shop --voice none --out "$PWD/xplico-first-run"
```

The CLI prints JSON with `out`, `map`, and `comment` paths. `out` is the PR-specific output folder inside `--out`. This boardless run writes `map.json`, `comment.md`, `run.json`, and `infographic/` brief, check, and prompt files under the printed `out` folder. It does not render `video.mp4`, `page.html`, or `infographic.png`; those need a checked `board.json`.

### Render all three artifacts offline from a checkout

This example uses the bundled fixture board and draws the infographic locally. It needs no network after dependencies are installed.

```sh
git clone https://github.com/komaksym/xplico.git
cd xplico
uv sync --python 3.12 --extra video
uv run playwright install chromium
uv run xplico doctor
uv run xplico explain --source fixture:shop \
  --board tests/data/boards/shop.json --infographic local --voice none \
  --out "$PWD/artifacts/explain"
```

On Linux, run `uv run playwright install --with-deps chromium` for the browser install. The output folder is `artifacts/explain/fixture-org-demo-1-50dc5a6c6a9e/`. It contains `video.mp4`, `page.html`, `infographic.png`, and the supporting evidence files listed below. With `--voice none`, the video is silent with captions; it is not narrated.

## Explain your own PR

1. Capture the pull request map without a board:

   ```sh
   xplico explain --source https://github.com/marshmallow-code/webargs/pull/832 \
     --voice none --out "$PWD/xplico-run"
   ```

   The printed `out` value is the PR folder; use it as `<OUT_DIR>` below. The printed `map` path is `<OUT_DIR>/map.json`.

2. Install the agent instructions or skill using the command in [Setup](https://github.com/komaksym/xplico/blob/main/README.md#setup), then start your agent in the target project folder. Use `xplico skill print` for any other agent or model. Use the [Quick start prompt](https://github.com/komaksym/xplico/blob/main/README.md#quick-start) with the pull request URL, or ask the agent to follow the installed xplico-explain instructions with `<OUT_DIR>` and the render command:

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
uv pip install --python "$(uv tool dir)/xplico/bin/python" \
  "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
```

For a checkout, install the model with `uv sync --extra video --extra voice --group voice-model`. On Linux, install `espeak-ng` first and add the voice extra to `.venv` with `uv pip install --torch-backend=cpu --python .venv/bin/python -e ".[voice]"` after `uv sync --extra video --group voice-model` to avoid CUDA wheels.

</details>

## Documentation

- [Architecture, checker guarantees, and infographic gate](https://github.com/komaksym/xplico/blob/main/docs/architecture.md)
- [Bundled `xplico-explain` skill](https://github.com/komaksym/xplico/blob/main/src/xplico/skill/SKILL.md)
- [System View flight test](https://github.com/komaksym/xplico/blob/main/docs/flight-tests/system-view-swarm-deploy-116/README.md)
- [Release checklist](https://github.com/komaksym/xplico/blob/main/docs/launch/PUBLISH.md)
- [Contributing](https://github.com/komaksym/xplico/blob/main/CONTRIBUTING.md)
- [Code of Conduct](https://github.com/komaksym/xplico/blob/main/CODE_OF_CONDUCT.md)
- [Security policy](https://github.com/komaksym/xplico/blob/main/SECURITY.md)
- [Changelog](https://github.com/komaksym/xplico/blob/main/CHANGELOG.md)

Released under the [MIT License](https://github.com/komaksym/xplico/blob/main/LICENSE).
