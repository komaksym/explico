# Review state

A reviewer creates a local review, checks freshness, and records a decision against the displayed revision.

## Sub-features

- `review-create` writes the 8-file review bundle and identities.
- `review-status` checks freshness of the captured basis.
- `review-mutate` mutates a local fixture (`edit-title`, `rerun-check`, `expire-checks`) to trigger stale state.
- `review-decide` records a decision for expected identities and refuses stale CAS expectations.
- `review-brief` produces computed facts (`brief.md` and `brief.json`) separately.

## How to get to it (user POV)

Run `prc review`, `status`, `fixture-mutate`, `decide`, or `brief` with a source.
Open `index.html` and `entry.md` before recording a decision.

## Driving it with CLI and Playwright

Preconditions: use a disposable store and `fixture:basic`.

- Run `.venv/bin/python -m prc.cli review --source fixture:basic --store "$VERIFY_STORE" --out "$VERIFY_PROOF/reviews"`. Save `snapshot_id`, `view_id`, and `out_dir` from stdout JSON.
- Confirm all 8 bundle files exist in `out_dir`: `index.html`, `infographic.svg`, `flow.svg`, `entry.md`, `manifest.json`, `snapshot.json`, `semantic.json`, and `view.json`.
- Capture a muted headless screenshot of `index.html` (with `AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio` or headless Chromium with `--mute-audio`) into `$VERIFY_PROOF/review-index.png` before deciding.
- Run `.venv/bin/python -m prc.cli status --source fixture:basic --store "$VERIFY_STORE"`. Require JSON `"status": "match"`.
- Set `SNAPSHOT` and `VIEW` to returned identities. Run `.venv/bin/python -m prc.cli decide --source fixture:basic --store "$VERIFY_STORE" --expect-snapshot "$SNAPSHOT" --expect-view "$VIEW" --reviewer verification --decision request_changes --confidence 70`.
- Require JSON `"recorded": "request_changes"`. Read the stored row before cleanup:

```sh
.venv/bin/python - "$VERIFY_STORE" "$SNAPSHOT" "$VIEW" "$VERIFY_PROOF" <<'PY'
import json, sqlite3, sys
from pathlib import Path
store, snapshot, view, proof = sys.argv[1:]
with sqlite3.connect((Path(store) / 'prc.sqlite').as_uri() + '?mode=ro', uri=True) as db:
    db.row_factory = sqlite3.Row
    row = dict(db.execute('SELECT * FROM decisions ORDER BY decision_id DESC LIMIT 1').fetchone())
assert (row['snapshot_id'], row['view_id']) == (snapshot, view)
assert (row['reviewer'], row['decision'], row['confidence']) == ('verification', 'request_changes', 70)
(Path(proof) / 'decision.json').write_text(json.dumps(row, indent=2) + '\n')
PY
```
- Run `status` with `--clock-offset 100000`. Require JSON `"status": "stale"` and `"verification"` in `"differences"`.
- Run `.venv/bin/python -m prc.cli fixture-mutate basic edit-title --store "$VERIFY_STORE"` (supported mutations: `edit-title`, `rerun-check`, `expire-checks`).
- Re-run `status` against the same store. Require JSON `"status": "stale"` and `"metadata"` in `"differences"`.
- Re-run `review` against the same store to publish a newer snapshot/view, then run `decide` with the old `$SNAPSHOT` and `$VIEW`. Require CAS refusal exit code `2`.
- Run `.venv/bin/python -m prc.cli brief --source fixture:basic --store "$VERIFY_STORE" --out "$VERIFY_PROOF/brief"`. Confirm both `brief.md` and `brief.json` exist and are nonempty.

## Gotchas

- Fixture mutations must use this run's store.
- Fixture semantic results do not prove live model review quality.
- Local decisions do not merge or publish GitHub PRs.
