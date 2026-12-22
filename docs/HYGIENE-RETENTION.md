# Xplico evidence retention policy

Tracked evaluation and review evidence stays available for inspection. A path in `.gitignore`, a local path string, or a `.codex` directory does not by itself justify deletion, establish a secret, or prove that publication is safe. Each category below has a separate purpose and review rule.

This policy records a repository audit. It is not owner acceptance of publication, licensing, PyPI ownership, or product release.

The evaluation tree was removed from the current working tree in PR #41 and preserved at the [`archive/eval-v0.2`](https://github.com/komaksym/xplico/tree/archive/eval-v0.2/eval) tag. References below to `eval/` record the retention history; those paths are not present on current `main`.

## Frozen evaluation packet images

The 243 historical PNG files under `eval/runs/2026-10-08-release-check/packets/**/*.png` are frozen reader-capture evidence in the `archive/eval-v0.2` tag. They were tracked on purpose as historical evaluation evidence before the archive cleanup, and new packet media stays out of ordinary changes.

The exception applies to this frozen evidence set. Evaluation outputs and private evidence are not generally allowed. A new packet image needs a named evaluation purpose and review before it enters Git.

## Path-bearing text evidence

The retention audit identified 32 tracked text files whose content includes local absolute home paths. These files fell into three review groups: 10 audit and documentation files, 3 documentation evidence files, and 19 evaluation output or record files. The evaluation tree later moved to the tag above. The current hygiene review found 17 tracked text files with home-style absolute paths: 16 local home paths and one standard GitHub Ubuntu Homebrew path. Eight editable documents or provenance records were scrubbed to portable or relative paths:

- `docs/PROVENANCE.md` (source workspace prefix omitted; local paths and SHA-256 values kept)
- `docs/launch/TRUSTWORTHY-PR-EXPLANATIONS.md`
- `docs/media/pr-graphics/pr-gate/provenance.json` (source path made relative; image hash kept)
- `docs/mvp/LOG.md`
- `docs/mvp/PLAN.md`
- `docs/mvp/diff-scene.md`
- `docs/internal/START-HERE.md`
- `prompts/xplico-rename-pr50.md` (external home-relative style reference documented; receipt prompt hash refreshed)

Temporary or private-workspace path strings and a private-repository reference were also scrubbed from `docs/launch/READINESS-2026-10-08.md`, `docs/internal/START-HERE.md`, and `docs/internal/PLANS.md`. A home-path string can disclose environment detail. It is neither a secret-plugin finding nor proof that the content is safe to publish. No live credential was found in the tracked-text scan; example and fixture addresses in captured evidence are not credentials and remain as evidence.

Review these files before exposing the repository through a new distribution surface, archive, package, dataset, or history export. Check the surrounding content for credentials, personal data, private repository material, and other disclosure risk. Continue to keep publication decisions separate from Git retention decisions.

### Preserved historical evidence with local path strings

These public historical records keep their local path strings for evidence and provenance integrity. Do not scrub or rewrite them without a content-based retention decision:

- `docs/design/closure-verifier.md` is a copied historical verifier report whose local design-workspace links and SHA-256 match the provenance table in `docs/PROVENANCE.md`.
- `docs/mvp/evidence/reconciliation/history/docs/mvp/evidence/stage6/results.json` is a recovered historical command record that includes a local prototype path.
- `docs/mvp/evidence/reconciliation/history/evidence-stage5/pr19/cf2927e42529d8ea/index.html` and `docs/mvp/evidence/reconciliation/history/evidence-stage5/pr19/cf2927e42529d8ea/map.json` are captured Stage 5 evidence. They include a private-workspace path string from the quoted source content plus example fixture addresses. Preserve them as public historical evidence.
- Captured PR blobs under `tests/data/explainer/blobs/` keep their source text, including captured temporary paths, for test and receipt fidelity.

### Historical hash records after the prc-to-explico-to-xplico renames

`docs/mvp/evidence/reconciliation/recovered.json` records each recovered file's Git blob hash at its source commit and at recovery commit `dbcbe63`. All twenty recorded hashes match the source commits and the recovery commit. Eight recovered files differ from their recorded hash in the current tree because PR #47 (`8b38572`) renamed `prc` to `explico`, and PR #50 (`280fb03`) renamed `explico` to `xplico`, in their text:

- `docs/mvp/evidence/reconciliation/history/evidence-stage5/card-11/comment.md` (written-by footer)
- `docs/mvp/evidence/reconciliation/history/evidence-stage5/card-19/comment.md` (written-by footer)
- `docs/mvp/evidence/reconciliation/history/evidence-stage5/pr11/a710429a52034015/index.html` (`window.prcTour` becomes `window.xplicoTour`)
- `docs/mvp/evidence/reconciliation/history/evidence-stage5/pr12/26ed8fadac86c489/index.html` (`window.prcTour` becomes `window.xplicoTour`)
- `docs/mvp/evidence/reconciliation/history/evidence-stage5/pr17/2e85e566fdcd1ec7/index.html` (`window.prcTour` becomes `window.xplicoTour`)
- `docs/mvp/evidence/reconciliation/history/evidence-stage5/pr19/cf2927e42529d8ea/index.html` (`window.prcTour` becomes `window.xplicoTour`)
- `docs/mvp/evidence/reconciliation/history/docs/mvp/evidence/stage6/results.json` (command name and checkout path)
- `docs/mvp/evidence/reconciliation/history/docs/mvp/evidence/stage7/e2e-pr11.md` (skill and CLI names)

The other twelve recovered blobs match current bytes. Keep `recovered.json` and the renamed evidence bytes unchanged; the eight mismatches record post-recovery rename drift, not a failed recovery.

All five media provenance records match their current prompt files. PR #50 (`280fb03`) refreshed `prompt_sha256` after the `explico` to `xplico` prompt edits, and the 0.3.1 branch refreshed the rename prompt receipt after documenting its external style reference, so those hashes cover the current prompt bytes. All five records' `image_sha256` values match their current `infographic.png` bytes. Keep the recorded prompt and image hashes as provenance; a later prompt edit needs its own hash refresh.

### Active tooling and CI path references

These active maintenance references are not historical evidence. They remain because the active verify contract, its regression test, or the standard GitHub Ubuntu runner uses them:

- `.agents/skills/verify/SKILL.md`
- `.agents/skills/verify/features/explain.md`
- `AGENTS.md`
- `tests/test_editorial_review_gate.py`
- `.github/workflows/pr.yml` (standard Homebrew path on the GitHub Ubuntu runner)

Change those references only with the owning tooling or CI change.

## PR review and provenance assets

The earlier tracked review visuals under `.codex-pr-infographics/` are retired, except for three historical PR visuals that remain tracked as public historical exceptions:

- `.codex-pr-infographics/bump-pr-gate-v1-2-0.png` is the visual for PR #45, embedded in that PR body at a pinned commit.
- `.codex-pr-infographics/explainer-provenance/infographic.png` is the visual for PR #28 and PR #46, embedded in those PR bodies at pinned refs.
- `.codex-pr-infographics/webargs-drawer.png` is the visual for PR #42, embedded in that PR body at a pinned commit.

Keep these three files in place for prior PR links and review evidence. Do not add new visuals there and do not restore the retired sets. The `source-recovery-r4/` set (`infographic.png`, `prompts/infographic.md`, `provenance.json`) and the `codecov-setup/` set were evidence for specific pull requests, not runtime inputs, a cache, or durable repository evidence. The cleanup removed both sets from the tracked index as a content retention decision, not because an ignore pattern matched them.

`.gitignore` ignores new `.codex-pr-infographics/` paths with explicit negations for the three tracked exceptions above. A PR body uses a GitHub-hosted URL for an attached image. Write ephemeral outputs under `artifacts/`, which `.gitignore` already ignores. A new curated agent-generated visual stays outside Git with its rendered image, prompt, and provenance together under a named review purpose.

## Internal planning and research records

Nine tracked files under `docs/internal/` are public historical planning and research records moved there before public cleanup. They are retained as historical records, not as current operator instructions or proof of release acceptance:

- `docs/internal/CONTEXT.md`
- `docs/internal/PLANS.md`
- `docs/internal/START-HERE.md`
- `docs/internal/reports/AI code comprehension Reddit and X.md`
- `docs/internal/reports/AI code comprehension last three months.md`
- `docs/internal/reports/AI code comprehension pain points.md`
- `docs/internal/reports/PR explainer video rendering bakeoff plan.md`
- `docs/internal/reports/PR explainer video rendering bakeoff results.md`
- `docs/internal/reports/PR explainer video rendering options.md`

Keep new internal research or planning material out of Git. A removal or content change to these nine files needs an explicit content-based task; an ignore pattern or local path string does not authorize it.

## Existing cleanups and the hygiene guard

The earlier cleanup removed 24 generated run logs under `eval/runs/2026-10-08-release-check/logs/`. Those files remain in main's prior commit `7d61740108a0635871a3e131e92f92f0b01a85b8`. It kept `docs/mvp/evidence/reconciliation/history/stage6-log.md` as useful Markdown, and the file keeps its current main bytes. Do not restore the logs or remove the Stage 6 Markdown as part of retention work.

Curated evidence stays tracked where present, including `docs/mvp/evidence`, `docs/media`, and path-bearing records. The retired evaluation tree stays at the `archive/eval-v0.2` tag. The three historical `.codex-pr-infographics/` visuals above stay tracked while new paths in that directory stay ignored. A tracked status is a retention decision; content and publication review still apply.

The release verifier runs `scripts/check-hygiene.sh` against the Git index before building. The guard rejects exact cache directory names, bytecode, root `dist` output, eval run logs, and `.private` directories. Real index tests cover forced additions, names containing newlines, and similarly named Markdown that must remain allowed. `tests/test_repo_hygiene_policy.py` checks this policy against the tracked index, the ignore rules, the home-path exception inventory, and provenance links. See [`.gitignore`](../.gitignore) for the ignore rules.

No tracked deletion or history rewrite follows from an ignore match or a local path string. A deletion needs a content-based retention decision and an explicit task that authorizes it.
