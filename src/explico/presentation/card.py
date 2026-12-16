"""Shared PR summary data helpers for comments, infographics, and review graphics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from explico.captions import shown
from explico.facts import (
    CHANGED as CHANGED,
)
from explico.facts import (
    CardStats as CardStats,
)
from explico.facts import (
    UntestedEntry as UntestedEntry,
)
from explico.facts import (
    brief_of as _brief_of,
)
from explico.facts import (
    compute_stats as compute_stats,
)
from explico.facts import (
    test_paths,
)
from explico.facts import (
    untested as untested,
)

LOOK_LIMIT = 3
RISK_LIMIT = 3


@dataclass(frozen=True, slots=True)
class LookEntry:
    id: str
    name: str
    path: str
    status: str


@dataclass(frozen=True, slots=True)
class RiskEntry:
    path: str
    reason: str


def _test_paths(brief: dict[str, Any]) -> set[str]:
    return test_paths({}, brief)


def _changed(m: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in m.get("symbols", []) if s.get("status") in CHANGED]


def headline(m: dict[str, Any], board: dict[str, Any] | None = None) -> str:
    """Prefer the final change summary, then the introduction or PR title."""
    if board is not None:
        for scene in board.get("scenes", []):
            if scene.get("type") == "outro" and scene.get("l1"):
                return str(scene["l1"])
        for scene in board.get("scenes", []):
            if scene.get("type") == "title" and scene.get("say"):
                return shown(scene["say"][0])
    return str(m.get("title", ""))


def _receipt_refs(board: dict[str, Any] | None) -> list[str]:
    """Displayed diff receipts first, then context receipts in board order."""
    if not board:
        return []
    refs: list[str] = []
    scenes = board.get("scenes", [])
    for scene in scenes:
        if scene.get("type") == "diff" and isinstance(scene.get("file"), str) and scene["file"]:
            for item in scene.get("lines", []):
                ref = item.get("ref", "") if isinstance(item, dict) else item
                if isinstance(ref, str) and ref:
                    refs.append(f"{scene['file']}:{ref}")
            for cue in scene.get("cues", []):
                if isinstance(cue, dict) and isinstance(cue.get("line"), str) and cue["line"]:
                    refs.append(f"{scene['file']}:{cue['line']}")
    for scene in scenes:
        cites = scene.get("cite")
        if isinstance(cites, list):
            for cite in cites:
                if isinstance(cite, dict) and isinstance(cite.get("line"), str) and cite["line"]:
                    refs.append(cite["line"])
        if scene.get("type") == "list" and isinstance(scene.get("items"), list):
            for item in scene["items"]:
                if isinstance(item, dict) and isinstance(item.get("cite"), str) and item["cite"]:
                    refs.append(item["cite"])
        if scene.get("type") == "receipt" and isinstance(scene.get("rows"), list):
            for row in scene["rows"]:
                if not isinstance(row, dict):
                    continue
                if isinstance(row.get("symbol"), str) and row["symbol"]:
                    refs.append(row["symbol"])
                edge = row.get("edge")
                if isinstance(edge, list) and len(edge) == 2:
                    refs.extend(sid for sid in edge if isinstance(sid, str) and sid)
                if isinstance(row.get("line"), str) and row["line"]:
                    refs.append(row["line"])
    return refs


def quoted_files(board: dict[str, Any] | None) -> frozenset[str]:
    """Files the board writer quoted: diff scenes plus cited receipt lines."""
    if not board:
        return frozenset()
    paths: set[str] = set()
    for scene in board.get("scenes", []):
        if isinstance(scene.get("file"), str):
            paths.add(scene["file"])
    for line in _receipt_refs(board):
        if "::" in line:
            continue
        path, _, num = line.rpartition(":")
        try:
            int(num)
        except ValueError:
            continue
        path = path.strip()
        if path:
            paths.add(path)
    return frozenset(paths)


def look_first(
    m: dict[str, Any], brief: Any = None, limit: int = 3, board: dict[str, Any] | None = None
) -> tuple[LookEntry, ...]:
    """Changed symbols displayed in the diff, then cited context and quoted files.

    Displayed symbols lead, then context symbols in cite order. Quoted-file symbols follow by
    changed lines, then coverage, then callers. Quoted lines outside changed symbols
    get a file-level entry. Unquoted symbols keep the coverage-first order.
    """
    tests = test_paths(m, brief)
    callers: dict[str, int] = {}
    for e in m.get("edges", []):
        callers[e.get("source", "")] = callers.get(e.get("source", ""), 0) + 1
        callers[e.get("target", "")] = callers.get(e.get("target", ""), 0) + 1
    test_symbols = {s["id"] for s in m.get("symbols", []) if s.get("path") in tests}
    covered = {
        e["target"]
        for e in m.get("edges", [])
        if e.get("source") in test_symbols
        and e.get("status") != "removed"
        and e.get("resolution") == "exact"
    }
    cands = [
        sym
        for sym in m.get("symbols", [])
        if sym.get("status") in CHANGED and sym.get("path") not in tests
    ]
    quoted = quoted_files(board)
    cited = cited_symbol_ids(cands, board)
    rank = {sid: i for i, sid in enumerate(cited)}

    def key(s: dict[str, Any]) -> tuple[int, int, int, int, int]:
        churn = s.get("added", 0) + s.get("removed", 0)
        if s["id"] in rank:
            return (0, rank[s["id"]], 0, 0, 0)
        if s.get("path") in quoted:
            return (1, 0, -churn, int(s["id"] not in covered), -callers.get(s["id"], 0))
        return (2, 0, int(s["id"] not in covered), -callers.get(s["id"], 0), -churn)

    ordered = sorted(cands, key=key)
    entries = [LookEntry(s["id"], s["qualname"], s["path"], s["status"]) for s in ordered]
    fallbacks = _file_fallbacks(m, brief, board, quoted)
    if fallbacks:
        first_rest = next((i for i, s in enumerate(ordered) if key(s)[0] != 0), len(entries))
        entries[first_rest:first_rest] = fallbacks
    return tuple(entries[:limit])


def _symbols_at_ref(cands: list[dict[str, Any]], ref: str) -> list[str]:
    if "::" in ref:
        return [sym["id"] for sym in cands if sym["id"] == ref]
    path, _, num = ref.rpartition(":")
    try:
        lineno = int(num)
    except ValueError:
        return []
    found: list[str] = []
    for sym in cands:
        if sym.get("path") != path.strip():
            continue
        span = sym.get("base_span") if lineno < 0 else sym.get("span")
        if isinstance(span, (list, tuple)) and len(span) == 2 and span[0] <= abs(lineno) <= span[1]:
            found.append(sym["id"])
    return found


def cited_symbol_ids(cands: list[dict[str, Any]], board: dict[str, Any] | None) -> list[str]:
    """Displayed diff symbols first, then cited lines, symbols and edge endpoints."""
    return list(
        dict.fromkeys(sid for ref in _receipt_refs(board) for sid in _symbols_at_ref(cands, ref))
    )


def _file_fallbacks(
    m: dict[str, Any],
    brief: Any,
    board: dict[str, Any] | None,
    quoted: frozenset[str],
) -> list[LookEntry]:
    """One entry per quoted code file with a line outside its changed symbols."""
    if not board:
        return []
    changed = _changed(m)
    with_symbols = {s.get("path") for s in changed}
    unmatched: set[str] = set()
    for ref in _receipt_refs(board):
        if "::" in ref:
            continue
        path, _, num = ref.rpartition(":")
        try:
            int(num)
        except ValueError:
            continue
        if not _symbols_at_ref(changed, ref):
            unmatched.add(path.strip())
    status = {f.get("path"): f.get("status") for f in m.get("files", []) if isinstance(f, dict)}
    return [
        LookEntry(
            f"file:{f['path']}", "file-level change", f["path"], status.get(f["path"]) or "modified"
        )
        for f in _brief_of(m, brief).get("files", [])
        if f.get("kind") == "code"
        and f["path"] in quoted
        and (f["path"] in unmatched or f["path"] not in with_symbols)
    ]


def risky(m: dict[str, Any], brief: Any = None) -> tuple[RiskEntry, ...]:
    """Brief files with a sensitive reason, round-robin by reason."""
    groups: dict[str, list[RiskEntry]] = {}
    for f in _brief_of(m, brief).get("files", []):
        if f.get("sensitive"):
            groups.setdefault(f["sensitive"], []).append(RiskEntry(f["path"], f["sensitive"]))
    for entries in groups.values():
        entries.sort(key=lambda r: r.path)
    ordered: list[RiskEntry] = []
    for i in range(max((len(v) for v in groups.values()), default=0)):
        for entries in groups.values():
            if i < len(entries):
                ordered.append(entries[i])
    return tuple(ordered)
