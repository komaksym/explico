# Board tools

Verify `explico board` subcommands (`guide`, `show`, `find`, `units`, `coverage`, `check`, `preview`).

## Drive the CLI

1. Generate a map with `explico explain --source fixture:shop --out <OUT>` (it writes into `<OUT>/<slug>/`, e.g. `<OUT>/<owner>-<repo>-<number>-<sha12>/`).
2. Run each subcommand against `<OUT>/<slug>/map.json`:
   - `explico board guide` — prints `BOARD.md` (includes `review_question` and `120 seconds`).
   - `explico board show --map <OUT>/<slug>/map.json` — lists numbered hunks.
   - `explico board find --map <OUT>/<slug>/map.json <needle>` — returns matching hunk lines.
   - `explico board units --map <OUT>/<slug>/map.json` — lists changed units for `reading`.
   - `explico board check --map <OUT>/<slug>/map.json <BOARD>` — exits 0 on valid boards, 2 on invalid citations or timing.
   - `explico board coverage --map <OUT>/<slug>/map.json <BOARD>` — reports covered vs uncovered diff lines.
   - `explico board preview --map <OUT>/<slug>/map.json <BOARD> --look sorting --out <PREVIEW>` — renders key stills without layout warnings.

## Gotchas

- `explico board check` and `preview` require `--source` or `--map`.
- Always pass `--look sorting` or default look; legacy light looks are removed.
