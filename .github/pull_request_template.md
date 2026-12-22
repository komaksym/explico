<!-- Replace every TODO with evidence from the final diff. Use one validation status. -->

## Summary
- What changed:
- Why it changed:
- Actual diff:
- Reviewer focus:

## Validation
- Overall status: TODO (replace with PASS, FAIL, or NOT RUN)
- Command:
- Result:
- Evidence:
- Limitations:

Finish the intended commit before the final check. Then run the repository gate:

```sh
bash scripts/verify-release.sh
```

The script runs the hygiene guard, lint, format, strict type checks, tests, build, clean-wheel installation, browser checks, and output checks. On exit 0, record the proof path from `artifacts/release/verify/latest-success.txt`. On a nonzero exit, record the failure and exit status. If this invocation wrote `latest-attempt.txt`, include its result and logs. If the gate failed before writing that pointer, cite the captured failure output and exit status. Do not cite an older attempt pointer or `latest-success.txt` as proof for the current commit. For a narrower check, name the exact command and its observed result. State any part of the change that the check does not exercise.

## Risks / Notes
- Migrations, configuration changes, rollout concerns, follow-up work, or limitations:

## Breaking changes
- None, or describe the break and its migration path:

## Visual summary
- Add a visual only when it helps a reviewer understand the problem, change, or effect.
- Prefer Mermaid for a small change.
- For a generated raster image, set one explicit browser cache, install Chromium into it, and render with the same `PLAYWRIGHT_BROWSERS_PATH`:

  ```sh
  export PLAYWRIGHT_BROWSERS_PATH="$PWD/artifacts/playwright-browsers"
  uv sync --python 3.12 --extra video
  uv run playwright install chromium
  # On Linux, use: uv run playwright install --with-deps chromium
  uv run xplico explain --source <PR URL> --board <board.json> --infographic local --voice none --out "$PWD/artifacts/pr-visual"
  ```

- Attach the rendered folder's `infographic.png` to this PR using the hosted URL that GitHub returns, and name the board or provenance path.
- Do not put a local filesystem path in place of a hosted image URL.
