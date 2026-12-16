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


def test_cli_exits_3_on_timeout() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "pr_watch_budget.py"),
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
    assert proc.returncode == 3
    assert proc.stdout.startswith("TIMEOUT_UNWATCH_HANDBACK:")
