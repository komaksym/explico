# Explainer

A reviewer receives three artifacts from one checked storyboard: infographic.png, video.mp4, and page.html.
Original source evidence and map.json remain internal records. The walkthrough, public map, and card are removed.

## Drive the real entry point

Run `prc explain` with a pinned source and authored board.
Default options when `--board` is supplied: `--look` defaults to `sorting` (the 3Blue1Brown `DEFAULT_LOOK`), `--voice` defaults to `kokoro` (or `auto` without `--board`), and `--infographic` defaults to `local` when `--voice` is not `none` and no PNG path is given.
The auto `--infographic local` gate enforces video duration `<= 120s` and a System View `review_question` on each cited scene. Running with `--voice none` and no `--infographic` skips auto-local generation so candidate prep writes `infographic/brief.json` and `infographic/check.json` and exits `2`.
For fixture runs without auto-local, pass `--infographic tests/data/infographic/shop-brief.png` or the current fixture infographic from release checks.
Render PR explainers through `prc explain --look sorting --voice kokoro` in System View: a System View board contains zero `diff` scenes.
Full output bundle in the output directory: `video.mp4`, `page.html`, `infographic.png`, `comment.md`, `narration.wav`, `run.json`, `board.json`, `map.json`, `phrases.json`, `keys/`, and `infographic/{brief.json,check.json}`.
`page.html` embeds base64 `narration.wav` (`data:audio/wav;base64,`) and `infographic.png` (`data:image/png;base64,`) for portable offline playback; copy `page.html` to a separate path to verify portability.
Run `scripts/verify_explainer_provenance.py --strict <exact output directory>` and require exit 0: `run.json` and `board.json` present, `check_passed: true`, `video.mp4`/`page.html`/`infographic.png` nonempty with a `pass` infographic verdict when recorded, `sorting` look, Kokoro voice, and 30.0–120.0s video duration. Require the JSON receipt to show `diff_scenes == 0`, `system_view == true`, and `waivers == []`; `--strict` exits non-zero whenever any opt-out waiver is active.
Require `check_passed: true` and all three nonempty product artifacts.
Require the infographic verdict and published hash in `run.json` to match the exact published bytes.
A build without a passing infographic must fail. It is not a complete review aid.

Run `AGENT_BROWSER_HEADED=false AGENT_BROWSER_ARGS=--mute-audio .venv/bin/python scripts/verify_page.py --page <exact page.html> --shots <new proof directory>`.
Require PASS for every scene, code hunk, previous/next, keyboard controls, narration, auto-advance, infographic, and coverage disclosure.
Inspect the screenshots. Verify the output hashes in report.json before handoff.
Inspect the `#priorities` excerpt syntax highlighting and one active `groups` scene on `#stage` (not only the initial `title` scene). Done when `#priorities` and `#reading` code excerpts show syntax highlighting, the `groups` scene screenshot is opened, and any numbered controls carry a visible legend. Record unexplained bare-number controls as defects and fail the handoff.
Probe the MP4 for 1920 by 1080, 30 fps, positive duration, and an audible stream.
Run `scripts/verify_video_audio.py <exact video.mp4>` and require exit 0 (`max_volume_db > -50.0`); `ffprobe` stream presence alone passes silent `--voice none` AAC tracks.
Run `prc listen <output directory>` and require the current Parakeet or fallback recognizer plus planted controls to pass.
Inspect decoded video frames from the exact video.
Before any human-facing video handoff, require an independent verifier to check the rendered artifact and audio receipt.
Run `python3 /Users/koval/.codex/hooks/vision_review.py shoot <exact video.mp4>`, inspect every transition strip and content frame (including a frame from an active `groups` scene when the board has one), record a `vision_review.py note` per shot, and pass `vision_review.py finish` (`verdict: "pass"`).
Run a separate human-lens editorial reviewer pass (distinct from mechanical QA) that rejects reskinned box-and-arrow slop or illegible visual metaphors and checks: (a) visual metaphor variety (distinct visual forms rather than all same-shaped boxes with text), (b) first-time reader comprehension in 60 seconds, (c) narration-to-visual sync, and (d) zero distracting polish defects.

Repeat stored-source generation with `--map` and the matching pinned `--git-dir`.
Require `map_source: stored` and identical source revisions.
Reject invalid receipt boards through the real CLI. An invalid board exits before writing `run.json`.
An infographic-gate failure (`InfographicMissingError`) exits `2` after staging failure evidence (`infographic/brief.json`, `infographic/check.json`, and `run.json` with `infographic.status: "failed"`).
Keep exit status and stderr as the failure record.
Run `bash scripts/verify-release.sh` before release readiness claims.

## Limits

Receipt checks establish quoted source, not every narration claim.
Provenance checks establish pipeline origin, look, voice, duration, and scene types, not narration quality or editorial taste.
Inspect each infographic arrow's direction, endpoint, dash pattern, and extra connectors yourself.
The geometric gate establishes connecting ink only.
`inventory.py` marks text files up to `4 MiB` as oversized only when their unified diff exceeds `64 KiB`; `units.py` preserves test roles when grouping changed files.
Silent `--voice none` is supported for local previews. Study and release narration must use Kokoro.
An analysis without a board can write internal evidence. It cannot satisfy the three-artifact study gate.
