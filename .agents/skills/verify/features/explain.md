# Explainer

Verify `xplico explain` end-to-end across `video.mp4`, `page.html`, and `infographic.png`. Run doctor first (see [SKILL.md](../SKILL.md#doctor)) and check the printed status before driving: `doctor` exits 0 even with Kokoro missing, so require `kokoro ok` before `--voice kokoro`. The base `xplico[video]` install renders captioned silent video with `--voice none`; Kokoro narration is optional and only used when explicitly requested. Never hand off a silent render as narrated.

## Drive the real entry point

Runnable strict example from the repository root:

```sh
OUT=$(mktemp -d)
BOARD="$OUT/board.json"
python - "$BOARD" <<'PY'
import json, sys
board = json.load(open("docs/flight-tests/system-view-swarm-deploy-116/board.json"))
for scene in board["scenes"]:
    if scene["type"] in ("groups", "list", "bars", "stats", "screens", "diff"):
        scene["review_question"] = "Does the change preserve the PR behavior?"
json.dump(board, open(sys.argv[1], "w"), indent=2)
PY
xplico explain --source github:swarm-deploy/swarm-deploy#116 \
  --map tests/data/trustworthiness/swarm-116/map.json \
  --board "$BOARD" --infographic local \
  --look stripe-editorial --voice kokoro --out "$OUT/root" > "$OUT/result.json"
BUNDLE=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["out"])' "$OUT/result.json")
```

- `--out <OUT>` is the output root. The JSON stdout `out` field is the slug path, `<OUT>/<owner>-<repo>-<number>-<head12>/` (for this example, `<OUT>/root/swarm-deploy-swarm-deploy-116-<head12>`). Use that JSON `out` value, not bare `<OUT>`, for every check below.
- The recorded flight-test board lacks per-scene `review_question`, which `--infographic local` requires on every source scene reached by the review; the temporary copy above adds one to every source scene. Do not pass the folder's sibling `infographic/infographic.png`: its footer still reads `PRC`, so the current OCR gate rejects it as `invented` and missing `xplico`. `--infographic local` also exercises Tesseract on a nested absolute temporary path.
- To verify silent captioned rendering, run `SILENT=$(mktemp -d); xplico explain --source fixture:shop --board tests/data/boards/shop.json --infographic local --voice none --out "$SILENT"`; check `run.json` shows `"voice": "none"` and `video.mp4` exists. `scripts/verify_video_audio.py` must reject that video; do not hand it off as narrated.

## `--infographic local` requirements

Use `--infographic local` only when the board qualifies:

- It needs `--board` and no other PNG. A board render with `--voice` other than `none` and no `--infographic` defaults to local; supply repeatable `--infographic <PNG>` paths to gate pre-rendered PNGs instead.
- Every source scene reached by the review needs a `review_question` about observable behavior: ends with `?`, at least three words, no `Verify`/`Trace`/`Inspect` lead, with source and matching test citations. System View scenes without one fail local generation.
- Local generation also requires the gated duration to be at most 120 seconds and `tesseract ok` in doctor; check `run.json` infographic verdict `pass` and `infographic/check.json` afterwards. Require `verdict: "pass"` with empty `failed_modes` for every candidate. A `tool` verdict can come from any unavailable or failing OCR/filter subprocess, not only nested path handling; inspect `failed_modes` and the error output to diagnose it.

## Verify the slug output

1. Provenance at the default strict gate, on the JSON slug path:
   ```sh
   python scripts/verify_explainer_provenance.py --strict "$BUNDLE"
   ```
   Confirm `xplico explain`, `stripe-editorial`, `kokoro`, System View (`diff_scenes == 0`, `system_view == true`), actual video duration 30–120s (30.0–120.0s), `check_passed: true`, nonempty `video.mp4`/`page.html`/`infographic.png`, and empty `waivers` (`[]`). The board-check silent estimate is a planning number, not this strict duration.
2. Real audible narration (never hand off `--voice none`):
   ```sh
   python scripts/verify_video_audio.py "$BUNDLE/video.mp4"
   ```
   A `--voice none` render fails this loudness gate by design.
3. Page inspection, headless and muted only:
   ```sh
   python scripts/verify_page.py --page "$BUNDLE/page.html" --shots "$OUT/shots"
   python scripts/app_states.py "$OUT/states"
   python scripts/app_states.py "$OUT/states" --capture
   ```
   These state checks build their own fixtures. Only `verify_page.py` drives the rendered page. Run the two `app_states.py` invocations separately: the plain run checks states; `--capture` is the separate screenshot run. Confirm `#priorities` and `#reading` render with syntax highlighting (`span[class^="t-"]` tokens on code excerpts), at least one active `groups` scene on `#stage`, and no unexplained bare-number items.

## Listen

Install a supported recognizer first: Muesli (`muesli-cli` or Muesli.app on macOS) for Parakeet, or `openai-whisper` with its base model.

```sh
xplico listen "$BUNDLE"
```

Require `passed: true` in the JSON summary (engine, lost, inconclusive) and inspect `<JSON-OUT>/listening.json`. Fix narration for every `lost` code name and rerender; do not hand off on lost tokens.

## Audit

The explain JSON reports `"independent_review": "pending"` when `review.json` is present. Pending blocks handoff even when `check_passed` is true.

- Start a fresh independent reviewer in a separate session. Give it the output folder and pinned source, including the original diff, without your conclusions. It copies `review.json` outside the folder, sets `reviewer` to its own session ID, preserves `round` and `sha256`, and records claims, omissions, links, graphics, and motion evidence. Set `status` to `passed` with empty `findings` or `changes_requested` with specific findings. A pass requires a changed `file:line` in `claims`, a timestamp in `motion`, and specific observations in all five fields.
- Submit with your writer session as author, then check:
  ```sh
  xplico audit "$BUNDLE" --submit "${RESPONSE:?Set the response path}" --author "${AUTHOR:?Set the writer session ID}"
  xplico audit "$BUNDLE"
  ```
  Require exit 0 / `passed`. The reviewer must differ from the author and from every previous reviewer: no self-approval and no reused verdict. On `changes_requested`, fix the board, rerender the same folder, and send the new round to a different reviewer.

## Visual and editorial gate

Before human-facing video handoff:

- Run `/Users/koval/.codex/hooks/vision_review.py shoot <JSON-OUT>/video.mp4` (`vision_review.py shoot`) and inspect the generated contact sheets. Record a note for every transition strip and content frame with `python3 /Users/koval/.codex/hooks/vision_review.py note <RECORD> <N> ok "<what the shot shows>"`; video strips need a 12-word-or-longer note because frames carry no text hash. Use the `Record:` path printed by shoot as `<RECORD>`.
- Dispatch an independent verifier and a separate human-lens editorial reviewer on the video and stills. Require `verdict: "pass"` covering:
  - visual metaphor variety (zero box-and-arrow slop)
  - concise pacing (around 60 seconds, <= 120s)
  - narration-to-visual sync
  - zero distracting polish defects
- Close with `python3 /Users/koval/.codex/hooks/vision_review.py finish <RECORD>`; require exit 0 and `PASS` after every shot is noted `ok`.

## Limits

- Offline fixture runs use `fixture:shop`; stored `--map` runs make no network request; live acquisition requires `GITHUB_TOKEN` or public GitHub access.
- `scripts/verify_page.py` needs the `agent-browser` CLI on PATH; `scripts/app_states.py` needs Playwright Chromium; `--infographic local` needs Tesseract.
- Waivers (`--allow-look`, `--allow-voice`, `--allow-code-scenes`, `--no-system-view`, non-default `--max-seconds`) require `--waiver-reason` and explicit user approval, and fail under `--strict`.
