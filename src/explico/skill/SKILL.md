---
name: explico-explain
description: Write a board.json storyboard for one pull request so explico can render its explainer video.
---

# explico-explain: write the board for one pull request video

Write one `board.json` file. `explico` turns it into a narrated 1920x1080 video, an interactive HTML page, and a gated infographic. `explico` checks cited code and explicit numeric assertions; review your prose against the captured diff so no citation supports a false claim. `explico` never posts to GitHub—it writes local files only. Tell the user you posted nothing.

Write for a reviewer who has never seen the PR. Use System View by default: zero diff scenes, short label text (24 characters or fewer), one idea per scene, 1 to 3 plain sentences under 20 words each, and total runtime under 120 seconds. Counts describe parsed symbols and resolved calls; check changed test files directly when unsupported languages appear.

## 1. Render the deterministic outputs and read `map.json`

Run `explico doctor` first. Video and page rendering require Chromium and ffmpeg. Use `--voice none` only when no voice backend is installed.

Fetch the PR map without a board:

```sh
explico explain --source <PR_URL_OR_SPEC> --out <OUT_DIR>
```

Read the generated `map.json` (title, files, symbols, edges, hunks, checks).

## 2. Read the board guide and follow it

Run `explico board guide` and follow its rules:
- Use System View (`title`, `groups`, `list`, `bars`, `stats`, `screens`, `outro`) with zero diff scenes unless the user asks for code walkthrough scenes.
- Keep every box short label to 24 characters or fewer.
- Set a concrete top-level `review_question` and keep total duration under 120 seconds.

## 3. Pick lines with `board show` and `board find`

Inspect exact line numbers and symbols before writing citations:

```sh
explico board show --map <OUT_DIR>/map.json
explico board find --map <OUT_DIR>/map.json <needle>
explico board units --map <OUT_DIR>/map.json
```

## 4. Write `board.json`

Write `<OUT_DIR>/board.json` grounded in `map.json`:
- Open with the real behavior change, not generic filler.
- Cite real line refs (`path:line`), symbol IDs (`path::name`), and edges on every factual scene.
- Populate top-level `reading` to explain every unit from `explico board units`.
- Use `{"show": "...", "speak": "..."}` when code names need spoken pronunciation.

## 5. Run `explico board check` until it passes

```sh
explico board check --map <OUT_DIR>/map.json <OUT_DIR>/board.json
```

Fix every citation, timing, label, or schema error until `explico board check` exits 0.

## 6. Run `explico board coverage` and say what is left out

```sh
explico board coverage --map <OUT_DIR>/map.json <OUT_DIR>/board.json
```

Note any large uncovered files or test gaps so the reviewer knows what the video intentionally skips.

## 7. Render the video with the board

Render the narrated System View bundle with the local review infographic:

```sh
explico explain --source <PR_URL_OR_SPEC> --map <OUT_DIR>/map.json --board <OUT_DIR>/board.json --look sorting --voice kokoro --infographic local --out <OUT_DIR>
```

Verify the 3 product outputs exist: `video.mp4`, `page.html`, and `infographic.png`, alongside the evidence files `map.json`, `board.json`, and `run.json`, plus `infographic/check.json`.

## 8. Review your own frames and fix them

Inspect rendered stills (`explico board preview` or video frames) and open `page.html`:
- Confirm zero text overlap, clipping, or broken layout.
- Confirm clicking cited elements opens the right diff hunk and `Play` works in `page.html` (and `page.html alone` opens cleanly).
- Confirm `infographic/check.json` passed OCR gating.
- Fix `board.json` and re-render if any frame is crowded or unclear.

## 9. Tell the user where the 3 artifacts are

Report the exact local paths for the 3 artifacts:
- `video.mp4`
- `page.html`
- `infographic.png`

State clearly that you posted nothing to GitHub, summarize the `review_question`, and mention any uncovered files from `explico board coverage`.
