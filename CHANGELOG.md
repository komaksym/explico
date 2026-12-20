# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Rewrote `README.md` into a concise open-source landing page and moved evaluation and architecture internals to `docs/evaluation.md` and `docs/architecture.md`.
- Moved internal planning documents (`PLANS.md`, `CONTEXT.md`, `START-HERE.md`, `reports/`) into `docs/internal/` and untracked local working directories (`.audit/`, `.scratch/`, `.codex-pr-infographics/`).
- Added standard community files (`CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`).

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

[Unreleased]: https://github.com/komaksym/explico/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/komaksym/explico/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/komaksym/explico/releases/tag/v0.1.0
