# Board tools

Verify `xplico board` subcommands (`guide`, `show`, `find`, `units`, `coverage`, `check`, `preview`).

`xplico board guide` is the only board command that needs no `--map` and no `--source`; it prints the board-writing guide. Every other board subcommand needs `--source` or `--map`.

## Runnable example

```sh
PREVIEW=$(mktemp -d)
MAP=tests/data/trustworthiness/swarm-116/map.json
BOARD=docs/flight-tests/system-view-swarm-deploy-116/board.json
xplico board guide
xplico board show --map "$MAP"
xplico board find --map "$MAP" Compose
xplico board units --map "$MAP"
xplico board check --map "$MAP" "$BOARD"
xplico board coverage --map "$MAP" "$BOARD"
xplico board preview --map "$MAP" "$BOARD" --look stripe-editorial --out "$PREVIEW"
```

Confirm outputs:

- `xplico board guide` — prints the System View preamble and `BOARD.md` text (includes per-scene and top-level `review_question`, `120 seconds`, valid title cue `claim`, and required `cite` objects with both `line` and exact `match`).
- `xplico board show --map "$MAP"` — lists numbered hunks for the swarm-116 map.
- `xplico board find --map "$MAP" Compose` — returns matching hunk lines.
- `xplico board units --map "$MAP"` — lists changed units for `reading`.
- `xplico board check --map "$MAP" "$BOARD"` — exits 0 on valid boards, 2 on invalid citations or timing; prints receipts, the silent board estimate, coverage summary, and any `warning:` risks.
- `xplico board coverage --map "$MAP" "$BOARD"` — reports covered vs uncovered diff lines.
- `xplico board preview --map "$MAP" "$BOARD" --look stripe-editorial --out <PREVIEW>` — renders key stills. Stills are nested at `<PREVIEW>/<board-stem>/keys/` (for `board.json`, `<PREVIEW>/board/keys/`), not at the `<PREVIEW>` root.

## Gotchas

- `xplico board check` rejects `cite` shape and missing, blank, or ellipses-only `match` values (`…`, `...`) with exit 2 and `receipts failed:` naming the scene and `cite[index]`. Malformed line strings passed to `ck.line()` report only the reference. Every grouped citation needs both `line` and `match`; `match` must be exact text from that diff line, not `why`.
- Preview can exit 0 and still print `warning: ...` layout warnings after the stills line. Exit 0 is not a clean preview: inspect every warning and the stills under the nested `keys/` folder.
- Keep the two durations separate: `xplico board check` prints a silent board estimate (for this board, about `87.7 s silent (voice none); guide target is 45-75 s`). Strict provenance is a separate gate on the actual `video.mp4`: 30–120s (30.0–120.0s) under `scripts/verify_explainer_provenance.py --strict`. A board estimate inside the guide target does not prove the strict duration.
- Preview stills use `--look stripe-editorial` (the default). Explicit `--look sorting` and `--look dark` remain available when comparability requires them.
