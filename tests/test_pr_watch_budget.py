"""Tests for PR watch time-budget enforcement."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from pr_watch_budget import (  # type: ignore[import-not-found]  # noqa: E402
    DEFAULT_MAX_WATCH_SECONDS,
    CheckStatus,
    evaluate_pr_watch,
)


def test_slow_ci_past_budget_forces_unwatch_handback() -> None:
    """2026-12-16 PR #47: 25m macOS ci stayed pending while fast checks passed."""
    checks = [
        CheckStatus("checks / title", "pass"),
        CheckStatus("checks / infographic", "pass"),
        CheckStatus("app-states", "pass"),
        CheckStatus("ci", "pending"),
    ]
    decision = evaluate_pr_watch(checks, elapsed_seconds=DEFAULT_MAX_WATCH_SECONDS + 1)
    assert decision.action == "TIMEOUT_UNWATCH_HANDBACK"
    assert "ci" in decision.pending_checks
    assert "unwatch_pull_request" in decision.reason


def test_slow_ci_within_budget_waits() -> None:
    checks = [
        CheckStatus("checks / title", "pass"),
        CheckStatus("app-states", "pass"),
        CheckStatus("ci", "pending"),
    ]
    decision = evaluate_pr_watch(checks, elapsed_seconds=120)
    assert decision.action == "WAIT"


def test_empty_checks_waits_instead_of_ready() -> None:
    decision = evaluate_pr_watch([], elapsed_seconds=10)
    assert decision.action == "WAIT"


def test_empty_checks_past_budget_times_out() -> None:
    decision = evaluate_pr_watch([], elapsed_seconds=DEFAULT_MAX_WATCH_SECONDS)
    assert decision.action == "TIMEOUT_UNWATCH_HANDBACK"


def test_cancelled_check_returns_rerun_or_handback_immediately() -> None:
    checks = [
        CheckStatus("checks / title", "pass", run_id=2),
        CheckStatus("app-states", "pass", run_id=2),
        CheckStatus("ci", "cancelled", run_id=2),
    ]
    decision = evaluate_pr_watch(checks, elapsed_seconds=60)
    assert decision.action == "RERUN_OR_HANDBACK"
    assert decision.cancelled_checks == ("ci",)


def test_superseded_run_does_not_poison_newer_passing_run() -> None:
    """PR #47 rollup had a superseded synchronize run alongside a newer edited run."""
    checks = [
        CheckStatus("gate", "fail", run_id=49800152774),
        CheckStatus("ci", "cancelled", run_id=49800152774),
        CheckStatus("checks / title", "cancelled", run_id=49800152774),
        CheckStatus("checks / title", "pass", run_id=49800153299),
        CheckStatus("ci", "pass", run_id=49800153299),
        CheckStatus("gate", "pass", run_id=49800153299),
    ]
    decision = evaluate_pr_watch(checks, elapsed_seconds=120)
    assert decision.action == "READY"


def test_fast_check_name_without_spaces_matches_fast_budget() -> None:
    checks = [CheckStatus("checks/title", "pending")]
    decision = evaluate_pr_watch(checks, elapsed_seconds=400)
    assert decision.action == "TIMEOUT_UNWATCH_HANDBACK"
    assert decision.pending_checks == ("checks/title",)


def test_failed_check_requires_fix_even_after_timeout() -> None:
    checks = [
        CheckStatus("checks / infographic", "fail"),
        CheckStatus("ci", "pending"),
    ]
    decision = evaluate_pr_watch(checks, elapsed_seconds=900)
    assert decision.action == "FIX_FAILURE"
    assert decision.failed_checks == ("checks / infographic",)


def test_all_passed_is_ready() -> None:
    checks = [
        CheckStatus("checks / title", "pass"),
        CheckStatus("app-states", "pass"),
        CheckStatus("ci", "pass"),
        CheckStatus("gate", "pass"),
    ]
    decision = evaluate_pr_watch(checks, elapsed_seconds=45)
    assert decision.action == "READY"


def test_cli_exit_codes_are_distinct() -> None:
    script = str(REPO / "scripts" / "pr_watch_budget.py")
    wait_proc = subprocess.run(
        [sys.executable, script, "--elapsed", "30", "--check", "ci=pending"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert wait_proc.returncode == 1
    assert wait_proc.stdout.startswith("WAIT:")

    timeout_proc = subprocess.run(
        [
            sys.executable,
            script,
            "--elapsed",
            "601",
            "--check",
            "app-states=pass",
            "--check",
            "ci=pending",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert timeout_proc.returncode == 3
    assert timeout_proc.stdout.startswith("TIMEOUT_UNWATCH_HANDBACK:")

    cancel_proc = subprocess.run(
        [sys.executable, script, "--elapsed", "30", "--check", "ci=cancelled"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cancel_proc.returncode == 4
    assert cancel_proc.stdout.startswith("RERUN_OR_HANDBACK:")
