# Evaluation and Release Gates

This document records historical internal evaluation scores and release gates previously summarized in `README.md`. The evaluation corpus and run files are no longer in the current working tree; they remain available at the [`archive/eval-v0.2`](https://github.com/komaksym/xplico/tree/archive/eval-v0.2/eval) tag.

## Saved Evaluation Scoreboard

- **Scoreboard:** [eval/runs/2026-10-06-full/scoreboard.md](https://github.com/komaksym/xplico/blob/archive/eval-v0.2/eval/runs/2026-10-06-full/scoreboard.md)
- **Total saved answers:** 480 across C1 through C5 (44 wrong answers)

| Condition | Artifact | Accuracy |
| --- | --- | --- |
| C0 | Frozen baseline (title + description, self-graded) | 32.3% |
| C1 | Card | 20.8% |
| C2 | Comment | 25.0% |
| C3 | Video | 46.9% |
| C4 | Doc | 69.8% |
| C5 | Map | 17.7% |

These results failed the frozen release targets, and C0 requires independent validation because its author also read and graded it. They measure an earlier output generation and do not certify the current product.

## Release Gates and Internal Status

- **Product and repository status:** [docs/mvp/STATUS.md](mvp/STATUS.md)
- **Evaluation requirements (historical):** [docs/mvp/EVAL.md](mvp/EVAL.md)
- **Human review session (archived):** [eval/human/2026-10-07.md](https://github.com/komaksym/xplico/blob/archive/eval-v0.2/eval/human/2026-10-07.md)
- **Stage 9 gate checklist:** [docs/mvp/PLAN.md](mvp/PLAN.md#stage-9-human-session-readme-launch-drafts)
- **System View flight test:** [docs/flight-tests/system-view-swarm-deploy-116/README.md](flight-tests/system-view-swarm-deploy-116/README.md)
- **Unpublished launch draft:** [docs/launch/TWEET.md](launch/TWEET.md)

## Release Verification

Run the isolated release check without unrelated workspace experiments:

```sh
bash scripts/verify-release.sh
```

It saves check logs, E2E output, a clean wheel install, and CLI media under `artifacts/release/verify/`. For current release operations and PyPI status, see [docs/launch/PUBLISH.md](launch/PUBLISH.md).
