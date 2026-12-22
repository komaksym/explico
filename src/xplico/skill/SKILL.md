---
name: xplico-explain
description: Write a board.json storyboard for one pull request so xplico can render its explainer video.
---

# xplico-explain: write the board for one pull request video

Write one `board.json` file. `xplico` turns it into an explainer 1920x1080 video, an interactive HTML page, and a gated infographic. Board checks verify cited code and explicit numeric assertions; they do not prove every prose claim. The infographic gate checks OCR text and connecting ink, not arrow direction. Review your prose and rendered frames against the captured diff so no citation supports a false claim. `xplico` never posts to GitHub; it writes local files only. Tell the user you posted nothing.

Write for a reviewer who has never seen the PR. Use System View by default: zero diff scenes, short label text (24 characters or fewer), one idea per scene, 1 to 3 plain sentences under 20 words each, and total runtime under 120 seconds. Set `review_question` on every source scene reached by the review: ask about observable behavior, end with `?`, use at least three words, and do not start with Verify, Trace, or Inspect. Counts describe parsed symbols and resolved calls; check changed test files directly when unsupported languages appear.

## 1. Render the deterministic outputs and read `map.json`

Run `xplico doctor` first. Video and page rendering require Chromium and ffmpeg. Read the `voice` line:
- Use `--voice none` unless the user explicitly requests narration. It renders a silent captioned video with no voice downloads or extra voice setup. Tell the user the video is silent.
- If the user explicitly requests narration and `xplico doctor` reports `kokoro ok`, use `--voice kokoro`.
- If the user explicitly requests narration on macOS and `xplico doctor` reports `say ok`, `--voice say` is another local option.
- Do not install voice packages or models without the user's approval. If the user explicitly requests Kokoro narration and approves installing it for a tool install, add both video and voice extras while keeping Playwright, then add the pinned spaCy model and rerun `xplico doctor`. On macOS, reinstall with both extras:

  ```sh
  uv tool install --reinstall --python 3.12 --with-executables-from playwright \
    "xplico[video,voice] @ git+https://github.com/komaksym/xplico"
  ```

  On Linux, install the eSpeak phonemizer runtime first (`sudo apt-get install -y espeak-ng`). `uv tool install` has no `--torch-backend` flag, so add the `voice` extra to the tool environment with `uv pip install --torch-backend=cpu` to avoid CUDA wheels:

  ```sh
  sudo apt-get install -y espeak-ng
  uv pip install --torch-backend=cpu --python "$(uv tool dir)/xplico/bin/python" \
    "xplico[voice] @ git+https://github.com/komaksym/xplico"
  ```

  Then add the pinned spaCy model to that tool environment without pip:

  ```sh
  uv pip install --python "$(uv tool dir)/xplico/bin/python" \
    "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
  ```

Fetch the PR map without a board:

```sh
xplico explain --source <PR_URL_OR_SPEC> --voice none --out <OUT_ROOT>
```

The CLI prints JSON with `out`, the PR-specific folder under `<OUT_ROOT>`, and `map`.
Use that printed `out` folder as `<OUT_DIR>` for the paths below, and read its `map.json`
(title, files, symbols, edges, hunks, checks).

## 2. Read the board guide and follow it

Run `xplico board guide` and follow its rules:
- Use System View (`title`, `groups`, `list`, `bars`, `stats`, `screens`, `outro`) with zero diff scenes unless the user asks for code walkthrough scenes.
- Keep every box short label to 24 characters or fewer.
- Set a concrete top-level `review_question` and a per-scene `review_question` on every source scene reached by the review. Keep total duration under 120 seconds.

## 3. Pick lines with `board show` and `board find`

Inspect exact line numbers and symbols before writing citations:

```sh
xplico board show --map <OUT_DIR>/map.json
xplico board find --map <OUT_DIR>/map.json <needle>
xplico board units --map <OUT_DIR>/map.json
```

## 4. Write `board.json`

Write `<OUT_DIR>/board.json` grounded in `map.json`:
- Open with the real behavior change, not generic filler.
- Cite real line refs (`path:line`), symbol IDs (`path::name`), and edges on every factual scene.
- Populate top-level `reading` to explain every unit from `xplico board units`.
- Use `{"show": "...", "speak": "..."}` when code names need spoken pronunciation.

## 5. Run `xplico board check` until it passes

```sh
xplico board check --map <OUT_DIR>/map.json <OUT_DIR>/board.json
```

Fix every citation, timing, label, or schema error until `xplico board check` exits 0.

## 6. Run `xplico board coverage` and say what is left out

```sh
xplico board coverage --map <OUT_DIR>/map.json <OUT_DIR>/board.json
```

Note any large uncovered files or test gaps so the reviewer knows what the video intentionally skips.

## 7. Render the video with the board

Use `--voice none` unless the user explicitly requests narration. Render the silent captioned System View bundle with the local review infographic:

```sh
xplico explain --source <PR_URL_OR_SPEC> --map <OUT_DIR>/map.json --board <OUT_DIR>/board.json --look stripe-editorial --voice none --infographic local --out <OUT_ROOT>
```

If the user explicitly requests narration and `xplico doctor` reports `kokoro ok`, render with `--voice kokoro` instead:

```sh
xplico explain --source <PR_URL_OR_SPEC> --map <OUT_DIR>/map.json --board <OUT_DIR>/board.json --look stripe-editorial --voice kokoro --infographic local --out <OUT_ROOT>
```

If the user explicitly requests narration on macOS and `xplico doctor` reports `say ok`, use `--voice say` instead. If Kokoro is missing, for example in a video-only setup, do not install it without the user's approval and do not silently substitute another voice; tell the user the video is silent unless they approve the optional install.

Verify the printed `out` folder contains the 3 product outputs: `video.mp4`, `page.html`, and `infographic.png`, alongside the evidence files `map.json`, `board.json`, and `run.json`, plus `infographic/check.json`. When you used `--voice none` or `--voice say`, tell the user whether the video is silent or uses the macOS system voice.

## 8. Review your own frames and fix them

Inspect rendered stills (`xplico board preview` or video frames) and open `page.html`:
- Confirm zero text overlap, clipping, or broken layout.
- Confirm clicking cited elements opens the right diff hunk and `Play` works in `page.html` (and `page.html alone` opens cleanly).
- Confirm `infographic/check.json` passed OCR gating.
- Fix `board.json` and re-render if any frame is crowded or unclear.

A complete render still needs a fresh independent reviewer. The installed skill adds the `xplico audit` submission and approval steps here; `review.json` stays pending until `xplico audit` passes.

## 9. Tell the user where the 3 artifacts are

Report the exact local paths for the 3 artifacts:
- `video.mp4`
- `page.html`
- `infographic.png`

State clearly that you posted nothing to GitHub, summarize the review questions, and mention any uncovered files from `xplico board coverage`.
