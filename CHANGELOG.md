# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.2] - 2026-12-23

### Changed

- Added light-mode and dark-mode README hero images and linked the 12-second demo video hosted on the latest GitHub release (`#52`, `#54`, `#56`).
- Synced the verification skill and feature recipes with the current Xplico CLI, covering version output, board citations, OCR paths, optional narration, and review checks (`#55`).
- Replaced the stale no-package-on-PyPI claim with timeless ownership guidance for the unverified public `0.1.0` distribution; installation remains GitHub-only.
- Prepared local package metadata and support docs for version `0.3.2`; PyPI publication remains pending.

### Fixed

- Aligned `BOARD.md` with `xplico board check`, rejected malformed or missing `cite.match` entries with structured receipts errors, documented `claim` as the only title cue verb, and ran Tesseract from the evidence image directory (`#53`).
- Documented DeepSeek V4.1 Flash as end-to-end tested for this MVP through `xplico skill print`, while keeping untested agents and models marked unverified (`#53`).

## [0.3.1] - 2026-12-21

### Changed

- Renamed the package and CLI from `explico` to `xplico` (`#50`).
- Rewrote `README.md` into a concise open-source landing page and moved evaluation and architecture internals to `docs/evaluation.md` and `docs/architecture.md`.
- Made Stripe Editorial the default look for new renders and previews; `sorting` and `dark` remain explicit look options.
- Moved internal planning documents (`PLANS.md`, `CONTEXT.md`, `START-HERE.md`, `reports/`) into `docs/internal/` and untracked local working directories (`.audit/`, `.scratch/`, `.codex-pr-infographics/`).
- Added standard community files (`CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`).
- Raised optional `voice` dependency floors to patched releases: `certifi>=2026.10.19`, `filelock>=4.3.0`, `setuptools>=84.1.0`, and `transformers==5.10.4`.
- Prepared local package metadata and support docs for version `0.3.1`; PyPI publication remains pending.

### Security

- Updated locked optional `voice` dependencies to clear OSV advisories `GHSA-6q48-6c7w-9gw2`, `GHSA-22wc-j8c9-7gxg`, `GHSA-xmj3-9gf7-h52w`, `GHSA-xrqw-3rrv-vx5w`, and related advisories in the same dependency graph.

### Fixed

- Corrected README and bundled skill guidance for skill destinations: Claude's `--dest` is a skills directory and Codex's `--dest "$PWD"` writes `AGENTS.md` in the target project folder.
- Documented the separate `xplico audit` approval and per-scene `review_question` requirements for local infographics.
- Clarified Xplico CLI, coding-agent, model, subscription, and API billing roles; marked Gemini CLI and other untested agents/models as unverified.
- Kept the GitHub-only install path while PyPI has no `xplico` release, and updated PyPI metadata with absolute README links, a current summary, and verified project URLs.
- Updated the PR template to attach `infographic.png` from the current local command and the bug report form to use `xplico explain` instead of the removed `xplico map`.
- Pointed historical evaluation references at the `archive/eval-v0.2` tag and refreshed release/status guidance around the MIT license, three current outputs, and pending publication gates.

## [0.2.0] - 2026-12-11

### Added

- 3Blue1Brown-inspired sorting look for explainer videos, made the default visual look (`#22`).
- CI PR body gate requiring an infographic image on pull requests (`#23`).
- Vision review (`vision_review.py`) and human-lens editorial review gate documentation and regression tests (`#21`).

## [0.1.0] - 2026-12-09

### Added

- Three-artifact publication from a single storyboard (`video.mp4`, `page.html`, and gated `infographic.png`) (`#16`).
- System View explanation level, flight-tested on `swarm-deploy#116` (`#11`).
- Source-grounded fact checks and OCR/geometric infographic gate (`#10`), including Tesseract 5.5.5 compatibility (`#20`).
- Audio loudness gate (`scripts/verify_video_audio.py`) blocking silent explainer video handoffs (`#19`).
- MIT License and v0.1.0 installation quickstart (`#18`).
- Shared `pr-gate` CI workflow (`#12`) and Codecov release coverage upload (`#13`).

### Fixed

- Kokoro TTS availability check and pipeline reuse (`#8`).

[Unreleased]: https://github.com/komaksym/xplico/compare/v0.3.2...HEAD
[0.3.2]: https://github.com/komaksym/xplico/releases/tag/v0.3.2
[0.3.1]: https://github.com/komaksym/xplico/releases/tag/v0.3.1
[0.2.0]: https://github.com/komaksym/xplico/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/komaksym/xplico/releases/tag/v0.1.0
