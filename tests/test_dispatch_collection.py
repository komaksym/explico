"""Rule table collection keeps each agent rule paired with its enforcement."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _agents_text() -> str:
    return (REPO / "AGENTS.md").read_text(encoding="utf-8")


def test_close_dispatch_row_is_present() -> None:
    assert "Close every dispatch" in _agents_text()


def test_transition_row_is_present() -> None:
    """2026-10-18: prototype clips showed two scenes at once at every cut."""
    text = _agents_text()
    for marker in (
        "one scene at a time",
        "tests/test_transitions.py",
        "hook case 8",
        "opens to its full height before its text shows",
    ):
        assert marker in text, f"AGENTS.md rule table must name {marker}"


def test_explainer_provenance_row_is_present() -> None:
    """2026-12-12: a standalone Skia script bypassed `xplico explain` entirely."""
    text = _agents_text()
    for marker in (
        "xplico explain --look stripe-editorial --voice kokoro",
        "System View",
        "scripts/verify_explainer_provenance.py",
        "tests/test_verify_explainer_provenance.py",
        "tests/test_dispatch_collection.py",
    ):
        assert marker in text, f"AGENTS.md rule table must name {marker}"


def test_strict_provenance_waiver_row_is_present() -> None:
    """2026-12-12: a waived provenance run must never pass as a clean System View PASS."""
    text = _agents_text()
    for marker in (
        "--strict",
        "waivers",
        "--waiver-reason",
        "diff_scenes == 0",
        "system_view == true",
    ):
        assert marker in text, f"AGENTS.md rule table must name {marker}"


def test_page_inspection_row_is_present() -> None:
    """2026-12-12: unhighlighted excerpts and unexplained bare numbers shipped."""
    text = _agents_text()
    for marker in (
        "scripts/verify_page.py",
        "#priorities",
        "#reading",
        "groups",
        "bare-number",
        "tests/test_verify_page_http.py",
    ):
        assert marker in text, f"AGENTS.md rule table must name {marker}"


def test_editorial_review_gate_row_is_present() -> None:
    """2026-12-10: blueprint/kinetic looks shipped without vision_review.py or editorial review."""
    text = _agents_text()
    for marker in (
        "vision_review.py",
        "human-lens editorial reviewer",
        "tests/test_editorial_review_gate.py",
    ):
        assert marker in text, f"AGENTS.md rule table must name {marker}"


def test_pr_watch_budget_row_is_present() -> None:
    """2026-12-16: PR #47 waited >30m on a 25m macOS ci job without a watch cap."""
    text = _agents_text()
    for marker in (
        "600s",
        "scripts/pr_watch_budget.py",
        "unwatch_pull_request",
        "tests/test_pr_watch_budget.py",
    ):
        assert marker in text, f"AGENTS.md rule table must name {marker}"
