"""Review stops shared by the clickable page and the local drawing."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from prc.changemap import parse_hunks
from prc.explainer.check import shown_files
from prc.explainer.highlight import attach_tokens
from prc.explainer.preflight import cited_refs
from prc.gitutil import GitError, read_blob, unified_diff

Ref = tuple[str, int]
Changes = dict[Ref, tuple[list[dict[str, Any]], int]]


@dataclass(frozen=True)
class Stop:
    scene: int
    title: str
    path: str
    line: int
    tests: tuple[tuple[str, int], ...]
    added: int
    removed: int
    excerpt: list[dict[str, Any]]


@dataclass(frozen=True)
class Review:
    stops: tuple[Stop, ...]
    cited: int
    total: int

    @property
    def coverage(self) -> str:
        scope = "Partial coverage" if self.cited < self.total else "Scene coverage"
        return f"{scope} · Scenes cite {self.cited} of {self.total} changed files"


def _paint_hunks(
    hunks: list[dict[str, Any]],
    path: str,
    repo: Path,
    base_sha: str,
    head_sha: str,
) -> None:
    lines = [ln for hk in hunks for ln in hk.get("lines", []) if "text" in ln]
    if not lines:
        return
    rows = [
        {"op": ln.get("op") or " ", "num": ln["old"] if ln.get("op") == "-" else ln["new"]}
        for ln in lines
    ]

    def _read(side: str, file_path: str) -> bytes:
        sha = head_sha if side == "new" else base_sha
        return read_blob(repo, f"{sha}:{file_path}")

    painted = False
    try:
        attach_tokens(rows, path, 0, None, head_sha, base_sha, hunks, reader=_read)
        painted = any(t.get("cls") for r in rows for t in r.get("tokens", []))
    except (GitError, RuntimeError, ValueError, OSError, UnicodeDecodeError):
        painted = False
    if not painted:
        try:
            attach_tokens(rows, path, 0, None, head_sha, base_sha, hunks, reader=None)
        except (RuntimeError, ValueError, OSError, UnicodeDecodeError):
            return
    for ln, r in zip(lines, rows, strict=True):
        if "tokens" in r:
            ln["tokens"] = r["tokens"]


def _input_source(
    board: dict[str, Any],
    m: dict[str, Any],
    repo: Path | None,
    scene: dict[str, Any],
    files: dict[str, Any],
    changed: Changes,
    refs: list[Ref],
) -> Ref | None:
    cites = scene.get("cite", [])
    groups = scene.get("groups", [])
    if not refs or not groups or not cites or files.get(refs[0][0], {}).get("kind") != "test":
        return None
    name = str(cites[0].get("match", ""))
    if not name.isidentifier():
        return None
    token = re.compile(rf"\b{re.escape(name)}\b")
    for entry in board.get("reading", []):
        if not token.search(entry["say"]) or groups[0]["title"].lower() not in entry["say"].lower():
            continue
        for unit in entry["units"]:
            path = unit.split("::")[0]
            file = files.get(path)
            if not file or file["kind"] == "test":
                continue
            hunks = file.get("hunks", [])
            if not hunks and repo and file["kind"] == "opaque":
                base_sha = str(m.get("base_sha", ""))
                head_sha = str(m.get("head_sha", ""))
                try:
                    diff = unified_diff(repo, f"{base_sha}:{path}", f"{head_sha}:{path}")
                except GitError:
                    continue
                hunks = [asdict(h) for h in parse_hunks(diff)]
                _paint_hunks(hunks, path, repo, base_sha, head_sha)
            for hunk in hunks:
                rows = list(hunk["lines"])
                for pos, row in enumerate(rows):
                    if row["op"] == "+" and token.search(row["text"]):
                        ref = path, row["new"]
                        changed[ref] = rows, pos
                        return ref
    for ref in refs:
        if ref in changed and files[ref[0]]["kind"] == "code":
            rows, pos = changed[ref]
            if token.search(rows[pos]["text"]):
                return ref
    return None


def _test_definition(m: dict[str, Any], path: str, line: int, changed: Changes) -> int:
    symbols = {s["id"]: s for s in m.get("symbols", []) if s["path"] == path and s.get("span")}
    helpers = {key for key, s in symbols.items() if s["span"][0] <= line <= s["span"][1]}
    callers = {
        edge["source"]
        for edge in m.get("edges", [])
        if edge["target"] in helpers
        and edge.get("resolution") == "exact"
        and edge["status"] != "removed"
    }
    definitions = []
    for key in callers & symbols.keys():
        symbol = symbols[key]
        name = symbol["qualname"].rsplit(".", 1)[-1]
        if not name.startswith("test_"):
            continue
        start, end = symbol["span"]
        for n in range(start, end + 1):
            if (path, n) in changed:
                rows, pos = changed[path, n]
                if re.search(rf"\bdef\s+{re.escape(name)}\s*\(", rows[pos]["text"]):
                    definitions.append(n)
                    break
    return min(definitions, default=line)


def review(board: dict[str, Any], m: dict[str, Any], repo: Path | None = None) -> Review:
    files = {f["path"]: f for f in m.get("files", [])}
    changed: Changes = {
        (path, -row["old"] if row["op"] == "-" else row["new"]): (hunk["lines"], n)
        for path, file in files.items()
        for hunk in file.get("hunks", [])
        for n, row in enumerate(hunk["lines"])
        if row.get("op") in ("+", "-") and row["text"].strip()
    }
    stops: list[Stop] = []
    seen: set[str] = set()
    symbols = {(s["path"], s["qualname"].rsplit(".", 1)[-1]) for s in m.get("symbols", [])}
    test_calls: dict[str, dict[str, int]] = {}
    listed_tests = []
    for ref in sorted(cited_refs(board)):
        if ref in changed and ref[1] > 0 and files[ref[0]].get("kind") == "test":
            rows, pos = changed[ref]
            if match := re.search(r"\b(test_\w+)\s*\(", rows[pos]["text"]):
                listed_tests.append((match[1], ref))
    for (path, line), (rows, pos) in changed.items():
        if line > 0 and files[path].get("kind") == "test":
            for name in re.findall(r"\b(\w+)\s*\(", rows[pos]["text"]):
                test_calls.setdefault(name, {}).setdefault(path, line)
    for index, scene in enumerate(board["scenes"]):
        refs = cited_refs({"scenes": [scene]})
        order = [c["line"] for c in scene.get("cite", [])]
        rank = {ref: i for i, ref in enumerate(order)}
        ordered = sorted(refs, key=lambda ref: (rank.get(f"{ref[0]}:{ref[1]}", len(rank)), ref))
        tests = [(p, n) for p, n in ordered if p in files and files[p].get("kind") == "test"]
        primary = _input_source(board, m, repo, scene, files, changed, ordered)
        if primary:
            ordered.insert(0, primary)
        for path, line in ordered:
            if (path, line) not in changed or path in seen or (path, line) in tests:
                continue
            for cite in scene.get("cite", []):
                if cite["line"].rsplit(":", 1)[0] != path:
                    continue
                name = cite["match"]
                if name.isidentifier() and "_" in name.strip("_"):
                    for test_name, ref in listed_tests:
                        if f"_{name.strip('_')}_" in f"_{test_name}_" and ref not in tests:
                            tests.append(ref)
                if (path, name) in symbols:
                    for test, n in test_calls.get(name, {}).items():
                        if all(p != test for p, _ in tests):
                            tests.append((test, _test_definition(m, test, n, changed)))
            groups = scene.get("groups", [])
            title = (
                " · ".join(g["title"] for g in groups[:2]) or scene.get("label") or Path(path).name
            )
            file = files[path]
            rows, hit = changed[path, line]
            stops.append(
                Stop(
                    index,
                    title,
                    path,
                    line,
                    tuple(tests),
                    file.get("added", 0),
                    file.get("removed", 0),
                    rows[max(0, hit - 4) : hit + 12],
                )
            )
            seen.add(path)
            break
        if len(stops) == 5:
            break
    return Review(tuple(stops), len(shown_files(board) & files.keys()), len(files))
