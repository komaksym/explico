"""Unit tests for pinning merged-PR visual URLs to the merge commit."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "pin_pr_visuals.py"
WORKFLOW = ROOT / ".github" / "workflows" / "pin-pr-visuals.yml"
TEMPLATE = ROOT / ".github" / "pull_request_template.md"
REPO = "komaksym/prc"
HEAD_REF = "feat/foo"
HEAD_SHA = "a" * 40
MERGE_SHA = "b" * 40


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pin_pr_visuals", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pin = _load()


def rewrite(body: str, *, exists: bool = True, seen: list[str] | None = None) -> str:
    def path_exists(path: str) -> bool:
        if seen is not None:
            seen.append(path)
        return exists

    result: str = pin.rewrite_body(
        body,
        repo=REPO,
        head_ref=HEAD_REF,
        head_sha=HEAD_SHA,
        merge_sha=MERGE_SHA,
        path_exists=path_exists,
    )
    return result


def blob(ref: str, path: str = "docs/pr-visuals/page.png") -> str:
    return f"![visual](https://github.com/{REPO}/blob/{ref}/{path}?raw=true)"


def test_branch_with_slashes_is_pinned_to_merge_sha() -> None:
    seen: list[str] = []
    out = rewrite(blob(HEAD_REF), seen=seen)
    assert out == blob(MERGE_SHA)
    assert seen == ["docs/pr-visuals/page.png"]


def test_url_encoded_branch_is_pinned() -> None:
    assert rewrite(blob("feat%2Ffoo")) == blob(MERGE_SHA)
    assert rewrite(blob("feat%2ffoo")) == blob(MERGE_SHA)


def test_head_sha_is_pinned() -> None:
    assert rewrite(blob(HEAD_SHA)) == blob(MERGE_SHA)


def test_already_pinned_merge_sha_is_idempotent() -> None:
    once = rewrite(blob(HEAD_REF))
    assert rewrite(once) == once
    assert rewrite(blob(MERGE_SHA)) == blob(MERGE_SHA)


def test_path_missing_at_merge_commit_is_untouched() -> None:
    assert rewrite(blob(HEAD_REF), exists=False) == blob(HEAD_REF)


def test_non_matching_urls_are_untouched() -> None:
    others = [
        blob("feat/other"),
        blob("main"),
        f"![x](https://github.com/other/repo/blob/{HEAD_REF}/docs/a.png?raw=true)",
        f"![x](https://github.com/{REPO}/blob/{HEAD_REF}/docs/a.png)",
        f"![x](https://github.com/{REPO}/tree/{HEAD_REF}/docs/a.png?raw=true)",
    ]
    body = "\n".join(others)
    assert rewrite(body) == body


def test_mixed_body_rewrites_only_existing_paths() -> None:
    keep = "docs/pr-visuals/keep.png"
    drop = "docs/pr-visuals/gone.png"
    body = f"{blob(HEAD_REF, keep)}\n{blob(HEAD_REF, drop)}\nprose"
    out = pin.rewrite_body(
        body,
        repo=REPO,
        head_ref=HEAD_REF,
        head_sha=HEAD_SHA,
        merge_sha=MERGE_SHA,
        path_exists=lambda path: path == keep,
    )
    assert blob(MERGE_SHA, keep) in out
    assert blob(HEAD_REF, drop) in out
    assert out.endswith("\nprose")


def test_workflow_pins_visuals_on_merged_close() -> None:
    text = WORKFLOW.read_text()
    assert "pull_request_target" not in text
    assert "types: [closed]" in text
    assert "github.event.pull_request.merged == true" in text
    assert "pull-requests: write" in text
    assert "scripts/pin_pr_visuals.py" in text
    assert re.search(r"actions/checkout@[0-9a-f]{40}", text), "checkout must pin a full SHA"
    assert "persist-credentials: false" in text


def test_template_documents_immutable_sha_urls() -> None:
    text = TEMPLATE.read_text()
    assert "blob/<commit-sha>" in text
    assert "raw=true" in text
    assert "auto-pinned" in text
