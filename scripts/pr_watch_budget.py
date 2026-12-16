"""Bound PR watch duration so agents never wait indefinitely on slow CI."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

DEFAULT_FAST_CHECKS_BUDGET_SECONDS = 300
DEFAULT_MAX_WATCH_SECONDS = 600

CheckState = Literal["pass", "fail", "pending", "cancelled", "skipped"]
WatchAction = Literal["READY", "WAIT", "FIX_FAILURE", "TIMEOUT_UNWATCH_HANDBACK"]

FAST_CHECK_PREFIXES = ("checks /", "pr/checks /", "app-states", "pr/app-states")


@dataclass(frozen=True)
class CheckStatus:
    """Normalized status of one PR check."""

    name: str
    state: CheckState


@dataclass(frozen=True)
class WatchDecision:
    """Actionable verdict for a watched PR."""

    action: WatchAction
    reason: str
    pending_checks: tuple[str, ...] = ()
    failed_checks: tuple[str, ...] = ()


def _is_fast_check(name: str) -> bool:
    return any(name.startswith(prefix) for prefix in FAST_CHECK_PREFIXES)


def evaluate_pr_watch(
    checks: Sequence[CheckStatus],
    elapsed_seconds: float,
    *,
    max_watch_seconds: int = DEFAULT_MAX_WATCH_SECONDS,
    fast_checks_budget_seconds: int = DEFAULT_FAST_CHECKS_BUDGET_SECONDS,
) -> WatchDecision:
    """Decide whether to wait, fix a failure, merge, or unwatch and hand back."""
    failed = tuple(c.name for c in checks if c.state == "fail")
    if failed:
        return WatchDecision(
            action="FIX_FAILURE",
            reason=f"Failing checks require a fix: {', '.join(failed)}",
            failed_checks=failed,
        )

    pending = tuple(c.name for c in checks if c.state == "pending")
    cancelled = tuple(c.name for c in checks if c.state == "cancelled")

    if not pending and not cancelled:
        return WatchDecision(
            action="READY",
            reason="All reported PR checks passed.",
        )

    if elapsed_seconds >= max_watch_seconds:
        blocked = pending + cancelled
        return WatchDecision(
            action="TIMEOUT_UNWATCH_HANDBACK",
            reason=(
                f"Watch budget {max_watch_seconds}s exceeded (elapsed {int(elapsed_seconds)}s); "
                "call unwatch_pull_request and hand back instead of waiting indefinitely."
            ),
            pending_checks=blocked,
        )

    fast_pending = tuple(c.name for c in checks if c.state == "pending" and _is_fast_check(c.name))
    if elapsed_seconds >= fast_checks_budget_seconds and fast_pending:
        return WatchDecision(
            action="TIMEOUT_UNWATCH_HANDBACK",
            reason=(
                f"Fast checks budget {fast_checks_budget_seconds}s exceeded with pending fast checks: "
                f"{', '.join(fast_pending)}"
            ),
            pending_checks=fast_pending,
        )

    return WatchDecision(
        action="WAIT",
        reason=f"Checks still running within {max_watch_seconds}s watch budget.",
        pending_checks=pending + cancelled,
    )


def _parse_check(raw: str) -> CheckStatus:
    if "=" not in raw:
        raise argparse.ArgumentTypeError(f"Expected NAME=STATE, got {raw!r}")
    name, state = raw.rsplit("=", 1)
    if state not in ("pass", "fail", "pending", "cancelled", "skipped"):
        raise argparse.ArgumentTypeError(f"Invalid check state {state!r} in {raw!r}")
    return CheckStatus(name=name, state=state)  # type: ignore[arg-type]


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning 0 on READY/WAIT, 2 on FIX_FAILURE, 3 on TIMEOUT_UNWATCH_HANDBACK."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--elapsed", type=float, required=True, help="Seconds elapsed watching the PR"
    )
    parser.add_argument("--max-watch-seconds", type=int, default=DEFAULT_MAX_WATCH_SECONDS)
    parser.add_argument(
        "--fast-checks-budget-seconds",
        type=int,
        default=DEFAULT_FAST_CHECKS_BUDGET_SECONDS,
    )
    parser.add_argument(
        "--check",
        dest="checks",
        action="append",
        default=[],
        type=_parse_check,
        help="Check status in NAME=STATE form (pass|fail|pending|cancelled|skipped)",
    )
    args = parser.parse_args(argv)
    decision = evaluate_pr_watch(
        args.checks,
        args.elapsed,
        max_watch_seconds=args.max_watch_seconds,
        fast_checks_budget_seconds=args.fast_checks_budget_seconds,
    )
    print(f"{decision.action}: {decision.reason}")
    if decision.action == "FIX_FAILURE":
        return 2
    if decision.action == "TIMEOUT_UNWATCH_HANDBACK":
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
