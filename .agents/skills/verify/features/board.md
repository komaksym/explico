# Board tools

A board writer finds changed code, measures coverage, and checks a story before rendering it.

## Sub-features

- `board-guide` prints current System View writing rules and the local render preamble.
- `board-show` displays captured code.
- `board-find` locates named code across files or a `--path` filter.
- `board-units` lists semantic units and roles from the diff.
- `board-coverage` reports quoted changes.
- `board-check` validates receipts, animation cues, `infobrief`, duration estimate, coverage/reading summary, and `note_risks`.
- `board-preview` renders keyframe PNG stills through headless Playwright Chromium.

## How to get to it (user POV)

Run `prc board guide`, `show`, `find`, `units`, `coverage`, `check`, or `preview`.
Use `--source fixture:shop` or a captured `--map`.

## Driving it with CLI and Playwright

Preconditions: shop fixture and `tests/data/boards/shop.json` exist. `guide`, `show`, `find`, `units`, `coverage`, and `check` need no browser; `board preview` launches headless Playwright Chromium (default `--look sorting`, default `--out artifacts/preview`).

- Run `.venv/bin/python -m prc.cli board guide`. Save stdout and require System View rules, type and cue rules, and the local render preamble.
- Run `.venv/bin/python -m prc.cli board show --source fixture:shop --store "$VERIFY_STORE" src/shop/cart.py`. Require checkout code.
- Run `.venv/bin/python -m prc.cli board find --source fixture:shop --store "$VERIFY_STORE" --path cart.py apply_discount`. Passing multiple needles searches all of them; require changed call or definition.
- Run `.venv/bin/python -m prc.cli board units --source fixture:shop --store "$VERIFY_STORE"`. Save stdout and verify changed units and test/production roles.
- Run `.venv/bin/python -m prc.cli board coverage --source fixture:shop --store "$VERIFY_STORE" tests/data/boards/shop.json`. Save its report.
- Run `.venv/bin/python -m prc.cli board check --source fixture:shop --store "$VERIFY_STORE" tests/data/boards/shop.json`. Require successful exit, verified receipts, duration estimate, and coverage/reading summary (`board check` also evaluates `infobrief`, auto-loaded `evidence.json` when present, and `note_risks`).
- Copy the shop board to `VERIFY_PROOF/invalid-board.json`. Remove the stats scene's first `card` cue.
- Run the same `board check` command against that copy. Save stdout, stderr, and the exit code.
- Require exit code 2 and stderr containing `card 0 needs a reveal cue`.
- Repeat with a fresh board copy. Set its groups scene's first cite `match` to `missing_verification_quote`.
- Require exit code 2 and stderr containing `missing_verification_quote` and `is not on that line`.
- Run `.venv/bin/python -m prc.cli board preview --source fixture:shop --store "$VERIFY_STORE" --out "$VERIFY_PROOF/preview" tests/data/boards/shop.json`. Require `2 * len(scenes)` keyframe PNG stills under `$VERIFY_PROOF/preview/<board>/keys/` (12 stills for `shop.json`).
- Preserve both invalid inputs, transcripts, and preview PNGs. `tests/test_explainer_check.py` provides additional checker coverage.

## Gotchas

- Preserve the original board when comparing runs.
- A successful check does not replace semantic source review.
