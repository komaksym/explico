# Contributing to explico

Thank you for your interest in contributing to `explico`!

## Development Setup

`explico` uses Python 3.12+ and [`uv`](https://docs.astral.sh/uv/) for dependency management.

```sh
git clone https://github.com/komaksym/explico.git
cd explico
uv sync --extra video
uv run playwright install chromium
uv run explico doctor
```

Make sure `git`, `ffmpeg`, `ffprobe`, and `tesseract` are installed and available on `PATH` if you work on video rendering or the infographic gate. For optional Kokoro voice development (Python 3.12 only), see [docs/architecture.md](docs/architecture.md#voice-setup-and-downloads).

## Verification

Run the full repository verification command before opening a pull request:

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest && uv build
```

You can also run repository hygiene checks with:

```sh
bash scripts/check-hygiene.sh
```

`tests/test_e2e_explain.py` exercises the CLI end to end against `fixture:shop` with `--voice none`. Video rendering tests skip when Chromium or `ffmpeg` is missing; run them with both installed before submitting renderer changes.

## Commit & Pull Request Guidelines

- Follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat(scope): ...`, `fix(scope): ...`, `docs(scope): ...`, `test(scope): ...`).
- Keep pull requests focused on a single concern and include tests for new behavior or bug fixes.
- Do not commit generated artifacts (`dist/`, `artifacts/`, `.audit/`, `.scratch/`, `.venv/`).
- Read [AGENTS.md](AGENTS.md) if you are using a coding agent to author PRs or render explainer demos in this repository.

## Code of Conduct

All contributors and maintainers are expected to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).
