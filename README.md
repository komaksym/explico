# explico

[![CI](https://img.shields.io/github/actions/workflow/status/komaksym/explico/pr.yml?branch=main&label=CI)](https://github.com/komaksym/explico/actions/workflows/pr.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

`explico` turns a GitHub pull request and an agent-authored storyboard into three local review artifacts: a narrated explainer video, a clickable walkthrough page, and a gated infographic. Code rows, symbols, and counts come from the captured Git diff, while your coding agent writes the story and `explico` checks every citation before rendering. Everything runs locally with no LLM API key required.

<!-- HERO MEDIA PLACEHOLDER: replace with hero.gif or screenshot showing video.mp4, page.html, and infographic.png -->
> **Demo preview coming soon:** a hero walkthrough showing all three outputs side by side (`video.mp4`, `page.html`, and `infographic.png`).

## Three Artifacts from One Storyboard

| Artifact | File | Purpose |
| --- | --- | --- |
| Explainer video | `video.mp4` | Narrated or captioned visual walkthrough of the PR storyboard. |
| Clickable page | `page.html` | Interactive scene-by-scene page: plays narration per scene, opens code hunks on GitHub, and displays the infographic. |
| Gated infographic | `infographic.png` | High-level diagram verified by OCR and geometric checks against `infographic/brief.json`. |

`explico explain` writes local files only; it never posts comments, uploads videos, or modifies remote repositories.

## Installation

Install from GitHub with [`uv`](https://docs.astral.sh/uv/) (with video rendering):

```sh
uv tool install "explico[video] @ git+https://github.com/komaksym/explico"
```

On CPU-only Linux, pass `--torch-backend=cpu` when installing the `voice` extra so `uv` does not pull CUDA wheels:

```sh
uv tool install --torch-backend=cpu "explico[video,voice] @ git+https://github.com/komaksym/explico"
```

Or run without a global install:

```sh
uvx --from git+https://github.com/komaksym/explico explico --help
```

> **Note:** Do not install `explico` from PyPI yet — the `explico` name on PyPI belongs to an unrelated package until a final PyPI package name is published.

From a local checkout (with video rendering):

```sh
uv sync --extra video
uv run playwright install chromium
uv run explico doctor
```

## Quickstart

1. **Check local dependencies:**

   ```sh
   explico doctor
   ```

2. **Capture PR evidence (`map.json`) in silent mode:**

   ```sh
   explico explain --source https://github.com/komaksym/linkedin-mdp/pull/12 \
     --voice none --out artifacts/explain
   ```

   This writes `artifacts/explain/<slug>/map.json` (where `<slug>` is `<owner>-<repo>-<number>-<head12>`).

3. **Install the coding-agent skill** so your agent can author `board.json` (pass `--dest <dir>` in non-interactive shells):

   ```sh
   explico skill install claude --dest ~/.claude/skills
   explico skill install codex --dest ~/.codex/skills
   ```

4. **Check the board and render all three artifacts** (`--infographic local` is the default, so no external PNG is required; pass `--infographic <path>` to use a custom rendered PNG):

   ```sh
   explico board check board.json --map artifacts/explain/<slug>/map.json
   explico explain --source https://github.com/komaksym/linkedin-mdp/pull/12 \
     --map artifacts/explain/<slug>/map.json --board board.json \
     --infographic local --voice none --out artifacts/explain
   ```

5. **Try the offline fixture example** from a local checkout:

   ```sh
   uv run explico board check tests/data/boards/shop.json --source fixture:shop
   uv run explico explain --source fixture:shop --board tests/data/boards/shop.json \
     --infographic tests/data/infographic/shop-brief.png \
     --voice none --out "$PWD/artifacts/explain"
   ```

## Requirements & Voice Setup

- **Base CLI:** Python 3.12 and `git` on `PATH`. Public GitHub PRs need no token; set `GITHUB_TOKEN` for private repositories or higher rate limits.
- **Video & page rendering:** the `video` extra (`playwright`), Chromium (`playwright install chromium`), `ffmpeg`, and `ffprobe`.
- **Infographic gate:** `tesseract` on `PATH` (required for board builds).
- **Narration (optional):** `--voice none` works everywhere without extra downloads. `--voice say` uses macOS `/usr/bin/say`. For local neural TTS via Kokoro (Python 3.12 only), see [Voice setup and downloads](docs/architecture.md#voice-setup-and-downloads).

## Documentation

- [Architecture, checker guarantees, and infographic gate](docs/architecture.md)
- [Evaluation scoreboard and release gates](docs/evaluation.md)
- [Bundled agent skill (`explico-explain`)](src/explico/skill/SKILL.md)
- [System View flight test (`swarm-deploy#116`)](docs/flight-tests/system-view-swarm-deploy-116/README.md)

## Contributing & License

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md), our [Code of Conduct](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md) before opening a pull request. See [CHANGELOG.md](CHANGELOG.md) for release history.

Released under the [MIT License](LICENSE).
