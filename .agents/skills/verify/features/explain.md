# Explainer

Verify `explico explain` end-to-end across `video.mp4`, `page.html`, and `infographic.png`.

## Drive the real entry point

1. Render through the real CLI (never a standalone script):
   ```sh
   explico explain --source <SPEC> --board <BOARD> --look sorting --voice kokoro --infographic local --out <OUT>
   ```
2. Run provenance verification at default strict gate:
   ```sh
   uv run python scripts/verify_explainer_provenance.py --strict <OUT>
   ```
   Confirm `explico explain`, `sorting`, `kokoro`, System View (`diff_scenes == 0`), duration <= 120s, and empty `waivers`.
3. Verify real audible narration (never hand off `--voice none`):
   ```sh
   uv run python scripts/verify_video_audio.py <OUT>/video.mp4
   ```
4. Inspect `page.html` with `scripts/verify_page.py` and headless Playwright:
   - Confirm `#priorities` and `#reading` render with syntax highlighting.
   - Confirm `groups` scenes have readable labels, valid citations, and no unexplained bare-number items.
   - Confirm `scripts/app_states.py` passes (`sorting`, `playback`, `damaged`).
5. Visual and editorial gate before human-facing video handoff:
   - Run `/Users/koval/.codex/hooks/vision_review.py shoot <OUT>/video.mp4` and inspect the generated contact sheets.
   - Dispatch an independent verifier / human-lens editorial reviewer on the video and stills. Require `verdict: "pass"` covering:
     - visual metaphor variety (zero box-and-arrow slop)
     - concise pacing (around 60 seconds, <= 120s)
     - narration-to-visual sync
     - zero distracting polish defects
   - Close with `vision_review.py finish`.

## Limits

- Offline fixture runs use `fixture:shop`; live PRs require `GITHUB_TOKEN` or public GitHub access.
- Waivers (`--allow-look`, `--allow-voice`, `--allow-code-scenes`, `--no-system-view`, non-default `--max-seconds`) require `--waiver-reason` and explicit user approval.
