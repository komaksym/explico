"""Validate the stable CI workflow required for PR merge policy."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "pr.yml"
CODECOV_ACTION = "codecov/codecov-action@303a32d7a59b442fa8d48b6a1cc6825c09c847a5"
PR_GATE_WORKFLOW = (
    "komaksym/pr-gate/.github/workflows/checks.yml@d2ec8c289eb49a3d8952adacfbbd940a1056ff9e"
)


def read_workflow() -> str:
    assert WORKFLOW.is_file(), f"missing stable workflow file: {WORKFLOW}"
    return WORKFLOW.read_text()


def test_ci_workflow_file_exists() -> None:
    assert WORKFLOW.is_file(), f"missing stable workflow file: {WORKFLOW}"


def test_ci_workflow_has_stable_names() -> None:
    text = read_workflow()
    assert "\n  checks:" in text, "the shared pr-gate job must stay named 'checks'"
    assert PR_GATE_WORKFLOW in text, "checks must pin komaksym/pr-gate v1.2.0 by commit SHA"
    assert "\n  ci:" in text, "the release verification job must stay named 'ci'"
    assert "\n  app-states:" in text, "the app-states job must stay named 'app-states'"
    assert "\n  infographic:" not in text, "infographic check is owned by shared pr-gate checks"
    assert "\n  gate:" in text, "job name must stay 'gate' for the ruleset check"


def test_gate_fails_when_ci_fails_or_is_cancelled() -> None:
    gate = read_workflow().split("\n  gate:", 1)[1]
    assert "if: always()" in gate, "a skipped gate counts as passing, so gate must always run"
    assert "needs: [checks, ci, app-states]" in gate, (
        "gate must wait for the shared checks, ci, and app-states"
    )
    assert "contains(needs.*.result, 'failure')" in gate
    assert "contains(needs.*.result, 'cancelled')" in gate


def test_ci_workflow_requires_app_states_job() -> None:
    job = read_workflow().split("\n  app-states:", 1)[1].split("\n  gate:", 1)[0]
    assert "tests/test_app_states.py" in job
    assert "scripts/app_states.py" in job


def test_gate_fails_when_a_prerequisite_is_skipped() -> None:
    gate = read_workflow().split("\n  gate:", 1)[1]
    assert "contains(needs.*.result, 'skipped')" in gate, (
        "a skipped prerequisite leaves the required checks incomplete"
    )


def test_ci_workflow_triggers_always() -> None:
    text = read_workflow()
    assert "pull_request" in text, "workflow must trigger on pull_request"
    assert "push" in text, "workflow must trigger on push"
    assert "workflow_dispatch" in text, "workflow must trigger on workflow_dispatch"


def test_ci_workflow_runs_release_verification() -> None:
    text = read_workflow()
    assert "scripts/verify-release.sh" in text, (
        "workflow must run the isolated release verifier that owns "
        "lint, mypy, tests, build, and real CLI E2E"
    )


def test_ci_workflow_supports_media_tests() -> None:
    text = read_workflow()
    assert "ffmpeg" in text, "workflow must install ffmpeg for media tests"
    assert "playwright" in text, "workflow must install Playwright browsers"
    assert "chromium" in text, "workflow must install Chromium for media tests"


def test_ci_workflow_avoids_duplicated_e2e() -> None:
    text = read_workflow()
    assert "explico explain" not in text, (
        "workflow must not duplicate the CLI E2E owned by verify-release.sh"
    )


def test_ci_workflow_has_permissions_timeout_evidence() -> None:
    text = read_workflow()
    assert "permissions:" in text, "workflow must declare minimal permissions"
    assert "contents: read" in text, "workflow must restrict to read contents"
    assert "timeout-minutes" in text, "workflow must bound the job runtime"
    assert "upload-artifact" in text, "workflow must upload verify logs as evidence"


def test_ci_workflow_bounds_each_job_with_ubuntu_timeout() -> None:
    text = read_workflow()
    ci = text.split("\n  ci:", 1)[1].split("\n  app-states:", 1)[0]
    app_states = text.split("\n  app-states:", 1)[1].split("\n  gate:", 1)[0]
    gate = text.split("\n  gate:", 1)[1]
    assert "\n    timeout-minutes: 20\n" in ci, (
        "ci must keep about 2x headroom over the optimized Ubuntu release-verification job"
    )
    assert "\n    timeout-minutes: 15\n" in app_states
    assert "\n    timeout-minutes: 5\n" in gate


def test_ci_runner_supports_zero_skip_ocr_checks() -> None:
    ci_job = read_workflow().split("\n  ci:", 1)[1].split("\n  app-states:", 1)[0]
    assert "runs-on: ubuntu-latest" in ci_job, (
        "ci uses ubuntu-latest to avoid macOS runner capacity cancellations"
    )
    assert (
        "ffmpeg" in ci_job
        and "brew install tesseract" in ci_job
        and "espeak-ng" in ci_job
        and "fonts-liberation" in ci_job
    ), "release tests require ffmpeg, Homebrew Tesseract 5.5, espeak-ng, and serif/sans fonts"


def test_ci_prepares_locked_wheel_cache_before_offline_verification() -> None:
    text = read_workflow()
    assert "uv export --frozen --extra video" in text
    assert "--no-dev --no-emit-project --no-hashes" in text
    assert "uv pip install --python" in text
    assert "--constraint" in text
    assert text.index("uv pip install --python") < text.index("bash scripts/verify-release.sh")


def test_ci_uploads_the_existing_release_coverage_with_oidc() -> None:
    text = read_workflow()
    ci = text.split("\n  ci:", 1)[1].split("\n  gate:", 1)[0]
    assert "fetch-depth: 0" in ci, "Codecov needs the base history for patch coverage"
    assert "id-token: write" in ci, "Codecov upload must use short-lived GitHub OIDC"
    assert CODECOV_ACTION in ci, "the upload action must use the reviewed immutable pin"
    assert "use_oidc: true" in ci
    assert "files: artifacts/release/verify/run-*/coverage.xml" in ci
    assert "disable_search: true" in ci, "the upload must name its only accepted report"
    assert "fail_ci_if_error: true" in ci, "a failed upload must fail release verification"
    assert ci.index("bash scripts/verify-release.sh") < ci.index(CODECOV_ACTION), (
        "coverage upload must follow the release verifier that creates the report"
    )
