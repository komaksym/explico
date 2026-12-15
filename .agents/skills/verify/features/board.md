# Board tools

Verify `prc board` subcommands (`guide`, `show`, `find`, `units`, `coverage`, `check`, `preview`).

`prc board guide` is the only board command that needs no `--map` and no `--source`; it prints the board-writing guide. Every other board subcommand needs `--source` or `--map`.

## Runnable example

```sh
PREVIEW=$(mktemp -d)
MAP=tests/data/trustworthiness/swarm-116/map.json
BOARD=docs/flight-tests/system-view-swarm-deploy-116/board.json
prc board guide
prc board show --map "$MAP"
prc board find --map "$MAP" Compose
prc board units --map "$MAP"
prc board check --map "$MAP" "$BOARD"
prc board coverage --map "$MAP" "$BOARD"
prc board preview --map "$MAP" "$BOARD" --look sorting --out "$PREVIEW"
```

Confirm outputs:

- `prc board guide` — prints `BOARD.md` text (includes `review_question` and `120 seconds`).
- `prc board show --map "$MAP"` — lists numbered hunks for the swarm-116 map.
- `prc board find --map "$MAP" Compose` — returns matching hunk lines.
- `prc board units --map "$MAP"` — lists changed units for `reading`.
- `prc board check --map "$MAP" "$BOARD"` — exits 0 on valid boards, 2 on invalid citations or timing; prints receipts, the silent board estimate, coverage summary, and any `warning:` risks.
- `prc board coverage --map "$MAP" "$BOARD"` — reports covered vs uncovered diff lines.
- `prc board preview --map "$MAP" "$BOARD" --look sorting --out <PREVIEW>` — renders key stills. Stills are nested at `<PREVIEW>/<board-stem>/keys/` (for `board.json`, `<PREVIEW>/board/keys/`), not at the `<PREVIEW>` root.

## Gotchas

- Preview can exit 0 and still print `warning: ...` layout warnings after the stills line. Exit 0 is not a clean preview: inspect every warning and the stills under the nested `keys/` folder.
- Keep the two durations separate: `prc board check` prints a silent board estimate (for this board, about `87.7 s silent (voice none); guide target is 45-75 s`). Strict provenance is a separate gate on the actual `video.mp4`: 30–120s (30.0–120.0s) under `scripts/verify_explainer_provenance.py --strict`. A board estimate inside the guide target does not prove the strict duration.
- Pass `--look sorting` (the default) for strict-comparable preview stills; legacy light looks are removed.
