"""Bound PR watch duration so agents never wait indefinitely on slow CI."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

DEFAULT_FAST_CHECKS_BUDGET_SECONDS = 300
DEFAULT_MAX_WATCH_SECONDS = 600

CheckState = Literal["pass", "fail", "pending", "cancelled", "skipped"]
WatchAction = Literal[
    "READY",
    "WAIT",
    "FIX_FAILURE",
    "TIMEOUT_UNWATCH_HANDBACK",
    "RERUN_OR_HANDBACK",
]

FAST_CHECK_PREFIXES = ("checks/", "pr/checks/", "app-states", "pr/app-states")

EXIT_CODES: dict[WatchAction, int] = {
    "READY": 0,
    "WAIT": 1,
    "FIX_FAILURE": 2,
    "TIMEOUT_UNWATCH_HANDBACK": 3,
    "RERUN_OR_HANDBACK": 4,
}


@dataclass(frozen=True)
class CheckStatus:
    """Normalized status of one PR check."""

    name: str
    state: CheckState
    run_id: int = 0
    started_at: str = ""


@dataclass(frozen=True)
class WatchDecision:
    """Actionable verdict for a watched PR."""

    action: WatchAction
    reason: str
    pending_checks: tuple[str, ...] = ()
    failed_checks: tuple[str, ...] = ()
    cancelled_checks: tuple[str, ...] = ()


def _normalize_check_name(name: str) -> str:
    return re.sub(r"\s*/\s*", "/", name.strip()).lower()


def _is_fast_check(name: str) -> bool:
    normalized = _normalize_check_name(name)
    return any(normalized.startswith(prefix) for prefix in FAST_CHECK_PREFIXES)


def _latest_checks(checks: Sequence[CheckStatus]) -> tuple[CheckStatus, ...]:
    """Keep only the latest entry per check name so superseded runs do not poison verdicts."""
    latest: dict[str, tuple[tuple[str, int, int], CheckStatus]] = {}
    for index, check in enumerate(checks):
        key = _normalize_check_name(check.name)
        order = (check.started_at, check.run_id, index)
        existing = latest.get(key)
        if existing is None or order >= existing[0]:
            latest[key] = (order, check)
    return tuple(item[1] for item in latest.values())


def evaluate_pr_watch(
    checks: Sequence[CheckStatus],
    elapsed_seconds: float,
    *,
    max_watch_seconds: int = DEFAULT_MAX_WATCH_SECONDS,
    fast_checks_budget_seconds: int = DEFAULT_FAST_CHECKS_BUDGET_SECONDS,
) -> WatchDecision:
    """Decide whether to wait, fix a failure, rerun, merge, or unwatch and hand back."""
    current = _latest_checks(checks)
    if not current:
        if elapsed_seconds >= max_watch_seconds:
            return WatchDecision(
                action="TIMEOUT_UNWATCH_HANDBACK",
                reason=(
                    f"No PR checks reported after {int(elapsed_seconds)}s "
                    f"(budget {max_watch_seconds}s); call unwatch_pull_request and hand back."
                ),
            )
        return WatchDecision(
            action="WAIT",
            reason="No PR checks reported yet; waiting for rollup to populate.",
        )

    failed = tuple(c.name for c in current if c.state == "fail")
    if failed:
        return WatchDecision(
            action="FIX_FAILURE",
            reason=f"Failing checks require a fix: {', '.join(failed)}",
            failed_checks=failed,
        )

    cancelled = tuple(c.name for c in current if c.state == "cancelled")
    if cancelled:
        return WatchDecision(
            action="RERUN_OR_HANDBACK",
            reason=(
                f"Cancelled checks will not resume on their own ({', '.join(cancelled)}); "
                "rerun once or call unwatch_pull_request and hand back."
            ),
            cancelled_checks=cancelled,
        )

    pending = tuple(c.name for c in current if c.state == "pending")
    if not pending:
        return WatchDecision(
            action="READY",
            reason="All reported PR checks passed.",
        )

    if elapsed_seconds >= max_watch_seconds:
        return WatchDecision(
            action="TIMEOUT_UNWATCH_HANDBACK",
            reason=(
                f"Watch budget {max_watch_seconds}s exceeded (elapsed {int(elapsed_seconds)}s); "
                "call unwatch_pull_request and hand back instead of waiting indefinitely."
            ),
            pending_checks=pending,
        )

    fast_pending = tuple(c.name for c in current if c.state == "pending" and _is_fast_check(c.name))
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
        pending_checks=pending,
    )


def _parse_check(raw: str) -> CheckStatus:
    if "=" not in raw:
        raise argparse.ArgumentTypeError(f"Expected NAME=STATE[@RUN_ID], got {raw!r}")
    name, rest = raw.rsplit("=", 1)
    run_id = 0
    if "@" in rest:
        state, raw_run_id = rest.rsplit("@", 1)
        try:
            run_id = int(raw_run_id)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"Invalid run id {raw_run_id!r} in {raw!r}") from exc
    else:
        state = rest
    if state not in ("pass", "fail", "pending", "cancelled", "skipped"):
        raise argparse.ArgumentTypeError(f"Invalid check state {state!r} in {raw!r}")
    return CheckStatus(name=name, state=state, run_id=run_id)  # type: ignore[arg-type]


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint: 0=READY, 1=WAIT, 2=FIX_FAILURE, 3=TIMEOUT_UNWATCH_HANDBACK, 4=RERUN_OR_HANDBACK."""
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
        help="Check status in NAME=STATE[@RUN_ID] form (pass|fail|pending|cancelled|skipped)",
    )
    args = parser.parse_args(argv)
    decision = evaluate_pr_watch(
        args.checks,
        args.elapsed,
        max_watch_seconds=args.max_watch_seconds,
        fast_checks_budget_seconds=args.fast_checks_budget_seconds,
    )
    print(f"{decision.action}: {decision.reason}")
    return EXIT_CODES[decision.action]


if __name__ == "__main__":
    sys.exit(main())
