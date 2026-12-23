# Xplico product and repository status

Updated 2026-12-21. This file is the current status entry point. Historical plans, logs, evaluations, and scoreboards retain the dates and results in their own files.

## Repository and distribution

- **Public repository:** [komaksym/xplico](https://github.com/komaksym/xplico), with `main` as the default branch. The project is MIT licensed in [LICENSE](../../LICENSE) and `pyproject.toml`.
- **PyPI:** No `xplico` release exists as of 2026-12-21. Both `https://pypi.org/pypi/xplico/json` and `https://pypi.org/simple/xplico/` return 404, so no published project or PyPI owner can be verified. `README.md` keeps the GitHub install path. See [PUBLISH.md](../launch/PUBLISH.md) before any upload.
- **Package metadata:** Version `0.3.1` (alpha) supports Python 3.12 (`>=3.12,<3.13`). README is the PyPI description, with absolute links and image URLs so it renders on both GitHub and PyPI.
- **CI:** [`.github/workflows/pr.yml`](../../.github/workflows/pr.yml) runs the shared `checks` job, the isolated release verification in `ci`, and the `app-states` browser suite. The `gate` job requires all three.

## Implemented product

The CLI provides `explain`, `board`, `skill`, `audit`, `doctor`, and `listen`. Historical map-only commands and the old `card.png`, `doc.html`, and `map.html` outputs are not part of the current product.

- A boardless `xplico explain --source ... --voice none --out ...` run writes `map.json`, `comment.md`, `run.json`, and `infographic/` brief, check, and prompt files without rendering the three product artifacts.
- A complete board render writes three product artifacts: `video.mp4`, `page.html`, and `infographic.png`. It also writes `map.json`, `board.json`, `run.json`, `comment.md`, `infographic/brief.json`, `infographic/check.json`, `infographic/prompt.md`, `review-request.json`, and `review.json`.
- `xplico board check` verifies cited lines, exact substrings, supported symbols and edges, cue references, and explicit numeric assertions. It does not prove every prose claim.
- `--infographic local` requires a board, `tesseract`, and a `review_question` on every source scene reached by the review. Missing or invalid scene questions fail generation.
- A complete render starts with a pending `review.json`. The separate `xplico audit` gate needs a fresh independent reviewer; `check_passed: true` does not replace it.
- `xplico skill install` supports `claude` and `codex`. Claude's `--dest` is a skills directory and receives `xplico-explain/SKILL.md`. Codex's `--dest "$PWD"` is the target project folder and receives or updates `AGENTS.md`. DeepSeek V4.1 Flash is end-to-end tested for this MVP via `xplico skill print`; Gemini CLI, Cursor, and other agents/models are untested for this MVP.

## Verification and acceptance

The repository check is `bash scripts/verify-release.sh`. It runs the hygiene guard, lint, format, strict types, tests, build, clean-wheel installation, browser checks, and output checks, and saves its proof under `artifacts/release/verify/`. Use the proof from the final commit; ignored receipts from older runs are not current proof.

Historical comprehension results failed their frozen targets and describe an earlier output generation. The evaluation corpus and runs were removed from the working tree in PR #41 and are preserved at the [`archive/eval-v0.2`](https://github.com/komaksym/xplico/tree/archive/eval-v0.2/eval) tag. See [docs/evaluation.md](../evaluation.md) and [docs/launch/READINESS-2026-10-08.md](../launch/READINESS-2026-10-08.md) for the historical record. They do not certify current behavior.

The [trustworthy PR explanation milestone record](../launch/TRUSTWORTHY-PR-EXPLANATIONS.md) and [recovered historical evidence](evidence/reconciliation/README.md) retain earlier proof and limits. Human usefulness acceptance and independent product-equivalence checks remain open.

## Remaining release work

1. Run the isolated release verification on the final commit and keep its proof path.
2. Complete human usefulness review and any remaining acceptance checks for the current output generation.
3. Keep README claims, dependencies, and tests current as the product changes.
4. Obtain the owner's explicit approval and verified PyPI ownership before any PyPI upload, repository push, or promotional post under D21 in [DECISIONS.md](DECISIONS.md).

No PyPI upload or promotional post has occurred. Using the [project verification skill](../../.agents/skills/verify/SKILL.md) exercises the current CLI and browser outputs; it does not establish human acceptance.
