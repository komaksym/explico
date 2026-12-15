#!/usr/bin/env python3
"""Pin merged-PR visual URLs to the immutable merge commit.

Branch names are deleted after merge, so ``blob/<branch>/...`` URLs rot.
Rewrite them to ``blob/<merge_commit_sha>/...`` when the path exists at the
merge commit, and patch the PR body. Pure ``rewrite_body`` is unit-tested in
``tests/test_pin_pr_visuals.py``; the CLI shells out to ``gh``.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote


def _lower_percent(text: str) -> str:
    return re.sub(r"%[0-9A-F]{2}", lambda match: match.group(0).lower(), text)


def candidate_refs(head_ref: str, head_sha: str) -> list[str]:
    encoded = quote(head_ref, safe="") if head_ref else ""
    refs: list[str] = []
    for ref in (head_ref, encoded, _lower_percent(encoded), head_sha):
        if ref and ref not in refs:
            refs.append(ref)
    return refs


def rewrite_body(
    body: str,
    *,
    repo: str,
    head_ref: str,
    head_sha: str,
    merge_sha: str,
    path_exists: Callable[[str], bool],
) -> str:
    if not body or not merge_sha:
        return body
    prefix_base = f"https://github.com/{repo}/blob/"
    pinned_prefix = f"{prefix_base}{merge_sha}/"
    out = body
    for ref in candidate_refs(head_ref, head_sha):
        pattern = re.compile(re.escape(f"{prefix_base}{ref}/") + r"([^\s?)\]]+)\?raw=true")

        def replace(match: re.Match[str]) -> str:
            path = match.group(1)
            if path_exists(path):
                return f"{pinned_prefix}{path}?raw=true"
            return match.group(0)

        out = pattern.sub(replace, out)
    return out


def _gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60, check=False)


def fetch_body(repo: str, number: str) -> str:
    result = _gh(["api", f"repos/{repo}/pulls/{number}"])
    if result.returncode:
        raise SystemExit(f"gh api pulls/{number} failed: {result.stderr.strip()}")
    return json.loads(result.stdout).get("body") or ""


def make_path_exists(repo: str, merge_sha: str) -> Callable[[str], bool]:
    cache: dict[str, bool] = {}

    def exists(path: str) -> bool:
        if path not in cache:
            encoded = quote(path, safe="/")
            result = _gh(["api", f"repos/{repo}/contents/{encoded}?ref={merge_sha}"])
            cache[path] = result.returncode == 0
        return cache[path]

    return exists


def patch_body(repo: str, number: str, body: str) -> None:
    # gh pr edit fails on komaksym/prc: Projects (classic) GraphQL deprecation (2026-12-15).
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
        json.dump({"body": body}, handle)
        payload = handle.name
    try:
        result = _gh(["api", "-X", "PATCH", f"repos/{repo}/pulls/{number}", "--input", payload])
    finally:
        Path(payload).unlink(missing_ok=True)
    if result.returncode:
        raise SystemExit(f"gh api PATCH pulls/{number} failed: {result.stderr.strip()}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True)
    parser.add_argument("--merge-sha", required=True)
    parser.add_argument("--head-ref", required=True)
    parser.add_argument("--head-sha", required=True)
    args = parser.parse_args(argv)

    body = fetch_body(args.repo, args.pr)
    rewritten = rewrite_body(
        body,
        repo=args.repo,
        head_ref=args.head_ref,
        head_sha=args.head_sha,
        merge_sha=args.merge_sha,
        path_exists=make_path_exists(args.repo, args.merge_sha),
    )
    if rewritten == body:
        print(f"PR #{args.pr}: no branch visual URLs to pin")
        return 0
    patch_body(args.repo, args.pr, rewritten)
    print(f"PR #{args.pr}: visual URLs pinned to {args.merge_sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
