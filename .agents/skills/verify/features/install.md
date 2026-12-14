# Skill installation

A user installs PRC's board-writing guidance for Claude or Codex and inspects the resulting files.

## Sub-features

- `install-claude` creates Claude guidance.
- `install-codex` creates Codex guidance.
- `install-rerun` handles existing destinations safely.

## How to get to it (user POV)

Run `prc skill install claude` or `prc skill install codex`.
Use `--dest` for disposable verification destinations.

## Driving it with the CLI

Preconditions: choose scratch destinations beside `VERIFY_STORE`.

- Run `.venv/bin/python -m prc.cli skill install claude --dest "$(dirname "$VERIFY_STORE")/claude"` twice (fresh install and clean rerun).
- Confirm 1 file `<dest>/prc-explain/SKILL.md` with `name: prc-explain` and the local-default strings (`--look sorting --voice kokoro --infographic local`, `review_question`, `zero diff scenes`, `infographic/check.json`). Copy it into `VERIFY_PROOF/install` before cleanup.
- Seed `<dest>/AGENTS.md` with unrelated text, then run `.venv/bin/python -m prc.cli skill install codex --dest "$(dirname "$VERIFY_STORE")/codex"` twice.
- Confirm unrelated existing text survives, exactly 1 `<!-- prc-explain:start -->` / `<!-- prc-explain:end -->` marker pair exists in `<dest>/AGENTS.md`, and the injected block contains the local-default strings (`--look sorting --voice kokoro --infographic local`, `review_question`, `zero diff scenes`, `infographic/check.json`). Preserve command transcripts and copied files.
- Test the no-`--dest` interactive guard with an isolated `HOME`: run `HOME="$(dirname "$VERIFY_STORE")/fake-home" .venv/bin/python -m prc.cli skill install claude </dev/null`. The guard prompts `[y/N]` and exits `2` on EOF without creating `.claude` under `HOME`.
- For collision and rerun behavior, follow `tests/test_skill.py`. Require unrelated existing text to survive.

## Gotchas

- Default destinations can modify real agent configuration. Always pass `--dest` during verification.
- Global installation requires permission under `docs/internal/START-HERE.md`.
- This installs prc-explain. The verification skill stays in `.agents/skills/verify`.
