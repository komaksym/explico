# Board tools

Verify `prc board` subcommands (`guide`, `show`, `find`, `units`, `coverage`, `check`, `preview`).

## Drive the CLI

1. Generate a map with `prc explain --source fixture:shop --out <OUT>`.
2. Run each subcommand against `<OUT>/map.json`:
   - `prc board guide` — prints `BOARD.md` (includes `review_question` and `120 seconds`).
   - `prc board show --map <OUT>/map.json` — lists numbered hunks.
   - `prc board find --map <OUT>/map.json <needle>` — returns matching hunk lines.
   - `prc board units --map <OUT>/map.json` — lists changed units for `reading`.
   - `prc board check --map <OUT>/map.json <BOARD>` — exits 0 on valid boards, 2 on invalid citations or timing.
   - `prc board coverage --map <OUT>/map.json <BOARD>` — reports covered vs uncovered diff lines.
   - `prc board preview --map <OUT>/map.json <BOARD> --look sorting --out <PREVIEW>` — renders key stills without layout warnings.

## Gotchas

- `prc board check` and `preview` require `--source` or `--map`.
- Always pass `--look sorting` or default look; legacy light looks are removed.
