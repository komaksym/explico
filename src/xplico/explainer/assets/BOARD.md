# Writing a storyboard for a pull request video

A storyboard (`board.json`) drives the narrated 1920x1080 video, interactive `page.html`, and local review infographic. `xplico board check` verifies citations, line refs, symbol IDs, edge pairs, and explicit numeric assertions; you are responsible for accurate prose.

## Story rules

- **Default to System View.** Use zero `diff` scenes unless the user explicitly asks for a code walkthrough. Explain the PR through `title`, `groups`, `bars`, `stats`, `list`, `screens`, and `outro` scenes.
- **Keep runtime under 120 seconds.** Target 60 to 90 seconds (about 130 to 210 spoken words across 5 to 7 scenes).
- **Open concretely.** Name the real behavior or bug in sentence one. No throat clearing ("This PR updates...", "In this video..."), no hype, no slogans.
- **Ground every API and default.** Use exact function names, flags, defaults, and file paths from `map.json`. Never invent numbers, behaviors, or test coverage.
- **Write active, spoken narration.** Use 1 to 3 short sentences per scene (under 20 words each). For code tokens that TTS mispronounces, write `{"show": "The `apply_discount` path", "speak": "The apply discount path"}`.
- **Keep labels short.** Every pill or box label inside `groups` must be 24 characters or fewer so it fits cleanly on 1920x1080 without wrapping or clipping.
- **State one `review_question`.** Top-level `review_question` names the single highest-value question a reviewer should verify in the diff.

## Board structure

```json
{
  "title": "Short PR title",
  "review_question": "Does the fallback preserve unknown dates?",
  "scenes": [ ... ],
  "reading": [
    {"units": ["src/app.py::parse_date"], "say": "Why this unit changed."}
  ]
}
```

### Cue timing (`cues`)

Each scene has `say` (list of strings or `{"show", "speak"}` dicts) and `cues` (ordered list of visual events):
- `at`: `[sentence_index, fraction]` (for example `[0, 0.0]` at sentence 0 start, `[1, 0.5]` halfway through sentence 1) or seconds offset.
- Never place a reveal cue at the exact end of a scene.
- Every `id` referenced by a cue must exist in the scene.

### Citations and receipts

Every factual scene must bind back to `map.json`:
- Line ref: `"path/to/file.py:42"` (head line) or `"path/to/file.py:-18"` (removed base line).
- Symbol ID: `"path/to/file.py::qualname"` from `map.json`.
- Edge pair: `["source_id", "target_id"]` from `map.json` `edges`.
- On `groups`, `bars`, `stats`, and `list`, attach `"cite": [{"line": "path:42", "match": "exact text on that line"}]` (or `"cite": "path:42"` on `list` items). Both `"line"` and `"match"` are required strings; `"match"` must be an exact substring from that diff line. On `page.html`, each cited element opens the exact diff hunk drawer and GitHub `#L` link.

## Scene types

### `title`
Opening beat. Fields: `kicker` (repo/PR label), `title` (one-line result), `sub` (optional scope), `say`. Omit `cues` (or use `[]`); `title` does not accept `show`, and its only allowed cue verb is `claim` (for example `[{"at": [0, 0.0], "do": "claim", "claim": 1}]`).

### `groups` (System View primary visual)
Shows components, data flow, and before/after state transitions as labeled boxes in 1 to 3 groups.
- `groups`: list of `{"id", "title", "sub", "tone", "items": [{"id", "text", "label", "tone", "cite"}]}`.
- `tone`: `"problem"` (vermillion), `"change"` (amber), `"part"` (sky blue), `"proof"` (green), `"context"` (grey). Keep meanings consistent with the color key.
- `edges`: optional list of `{"from": "item_id", "to": "item_id", "label": "...", "tone": "..."}`.
- `cues`: `show`, `focus` (`id`), `dim` (`id`), `mark` (`id`, `text`: `"✓"` or `"✗"`), `edge` (`from`, `to`), `note` (`id`, `text`).
- Keep item `text` concise (<= 24 characters) and `groups` to at most 3 columns so boxes stay readable at 1920x1080.

### `list`
Ordered takeaways, checks, or edge cases (2 to 5 items).
- `heading`, `items`: `[{"id", "text", "tone", "cite"}]`, `say`, `cues` (`show` each `id`).

### `bars` and `stats`
Quantitative comparisons grounded in `map.json` or explicit diff constants.
- `bars`: `heading`, `items`: `[{"id", "label", "value", "max", "unit", "tone"}]`, `cite`, `say`, `cues`.
- `stats`: `heading`, `items`: `[{"id", "value", "label", "tone"}]`, `cite`, `say`, `cues`.
- Never show unexplained bare numbers; always pair numbers with units and context.

### `screens`
Real before/after UI screenshots from PR evidence (`evidence/` beside `map.json`).
- `images`: `[{"path": "shot-0.png", "label": "Before"}]`, `caption`, `source_url`, `say`, `cues`.

### `diff` (opt-in code walkthrough only)
Only use when the user explicitly requests a code-level walkthrough (not default System View).
- `file`, `lines` (line refs from `xplico board show`), `say`, `cues` (`show`, `focus`, `note`).

### `outro`
Closing summary and reviewer starting point.
- `l1`: one-sentence result (used as the headline).
- `l2`: where to start reviewing (file/symbol).
- `cmd`: optional command or check reference.
- `say`, `cues` (`l1`, `l2`, `cmd` revealed before scene end).

## `reading` (full page explanation)

Include top-level `reading` so `page.html` explains every changed unit returned by `xplico board units`:
- Each entry maps `"units": ["path::symbol", ...]` to a plain `"say"` sentence.
- Run `xplico board check` to verify every unit is covered and every citation resolves.

## Board tools

- `xplico board guide` — print this guide.
- `xplico board show --map map.json [paths...]` — inspect numbered hunks and valid line refs.
- `xplico board find --map map.json <needles...>` — search hunks for symbols or strings.
- `xplico board units --map map.json` — list all changed units for `reading`.
- `xplico board check --map map.json board.json` — validate schema, citations, timing, and coverage.
- `xplico board coverage --map map.json board.json` — report covered vs uncovered diff lines.
- `xplico board preview --map map.json board.json --out preview/` — render key stills to inspect layout before full video render.
