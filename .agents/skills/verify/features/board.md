# Board tools

Verify `prc board` subcommands (`guide`, `show`, `find`, `units`, `coverage`, `check`, `preview`).

## Drive the CLI

1. Generate a map with `prc explain --source fixture:shop --out <OUT>` (it writes into `<OUT>/<slug>/`, e.g. `<OUT>/<owner>-<repo>-<number>-<sha12>/`).
2. Run each subcommand against `<OUT>/<slug>/map.json`:
   - `prc board guide` — prints `BOARD.md` (includes `review_question` and `120 seconds`).
   - `prc board show --map <OUT>/<slug>/map.json` — lists numbered hunks.
   - `prc board find --map <OUT>/<slug>/map.json <needle>` — returns matching hunk lines.
   - `prc board units --map <OUT>/<slug>/map.json` — lists changed units for `reading`.
   - `prc board check --map <OUT>/<slug>/map.json <BOARD>` — exits 0 on valid boards, 2 on invalid citations or timing.
   - `prc board coverage --map <OUT>/<slug>/map.json <BOARD>` — reports covered vs uncovered diff lines.
   - `prc board preview --map <OUT>/<slug>/map.json <BOARD> --look sorting --out <PREVIEW>` — renders key stills without layout warnings.

## Gotchas

- `prc board check` and `preview` require `--source` or `--map`.
- Always pass `--look sorting` or default look; legacy light looks are removed.
