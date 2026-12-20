"""Stage 5: the PR card (card.png) and the PR comment (comment.md with Mermaid).

Failure modes from docs/mvp/PLAN.md, each one a test here. Written before the
implementation; they fail until `explico.presentation.card` and
`explico.presentation.comment` exist.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from explico.identity import to_jsonable
from explico.presentation import card, comment
from map_sample import shop_map

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT / "tests" / "data" / "explainer" / "maps"
DOCS_ONLY = json.loads((ROOT / "tests" / "data" / "card" / "docs_only.json").read_text())


def load_map(name: str) -> dict[str, Any]:
    return dict(json.loads((MAPS / f"{name}.json").read_text()))


def shop_dict() -> dict[str, Any]:
    return dict(to_jsonable(shop_map()))


def large_dict(changed: int = 20) -> dict[str, Any]:
    """A synthetic map with `changed` changed symbols in one call chain."""
    symbols = [
        {
            "id": f"src/pkg/mod.py::func_{i:03d}",
            "path": "src/pkg/mod.py",
            "qualname": f"func_{i:03d}",
            "kind": "function",
            "status": "modified",
            "span": [i, i + 2],
            "base_span": [i, i + 2],
            "added": 3,
            "removed": 1,
            "hunks": [],
            "call_sites": i % 5,
        }
        for i in range(changed)
    ]
    edges = [
        {
            "source": f"src/pkg/mod.py::func_{i:03d}",
            "target": f"src/pkg/mod.py::func_{i + 1:03d}",
            "status": "added" if i % 2 else "kept",
            "resolution": "exact",
        }
        for i in range(changed - 1)
    ]
    tour: list[dict[str, Any]] = [{"focus": [], "kind": "overview", "via": None}]
    tour += [{"focus": [s["id"]], "kind": "entry", "via": None} for s in symbols]
    tour.append({"focus": [], "kind": "summary", "via": None})
    return {
        "pr": "acme/big#99",
        "url": None,
        "title": "Grow the chain",
        "author": "bot",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "brief": {
            "pr": "acme/big#99",
            "title": "Grow the chain",
            "head_sha": "b" * 40,
            "files": [
                {
                    "path": "src/pkg/mod.py",
                    "kind": "code",
                    "added": 60,
                    "removed": 20,
                    "named": True,
                    "sensitive": None,
                }
            ],
            "checks": [{"name": "ci", "state": "passed"}],
            "mismatches": [],
            "look_first": [],
        },
        "files": [],
        "symbols": symbols,
        "edges": edges,
        "tour": tour,
    }


def changed_ids(m: dict[str, Any]) -> set[str]:
    return {s["id"] for s in m["symbols"] if s["status"] in ("added", "modified", "deleted")}


def edge_status(m: dict[str, Any]) -> dict[tuple[str, str], str]:
    return {(e["source"], e["target"]): e["status"] for e in m["edges"]}


# --- Mermaid edges exist in map.json with the same status ---


@pytest.mark.parametrize("name", ["pr12", "pr17", "pr14"])
def test_mermaid_edges_exist_in_map_with_same_status(name: str) -> None:
    m = load_map(name)
    block = comment.mermaid_block(m)
    known = edge_status(m)
    edges = re.findall(r"(n\d+)\s+(-->|-\.->|---)\s+(n\d+)", block)
    assert edges, "diagram must contain at least one edge"
    ids = comment.select_nodes(m)
    index = {f"n{i + 1}": sid for i, sid in enumerate(ids)}
    want = {"-->": "added", "-.->": "removed", "---": "kept"}
    for src, form, dst in edges:
        assert (index[src], index[dst]) in known, f"{src}->{dst} is not in map.json"
        assert known[index[src], index[dst]] == want[form], f"wrong status for {src}->{dst}"


def test_mermaid_edges_match_shop_map() -> None:
    m = shop_dict()
    block = comment.mermaid_block(m)
    assert comment.check_mermaid(block) == []
    known = edge_status(m)
    ids = comment.select_nodes(m)
    index = {f"n{i + 1}": sid for i, sid in enumerate(ids)}
    for src, _form, dst in re.findall(r"(n\d+)\s+(-->|-\.->|---)\s+(n\d+)", block):
        assert (index[src], index[dst]) in known


# --- Mermaid labels survive hostile input ---


@pytest.mark.parametrize(
    ("qualname", "label"),
    [
        ('command["nested.run"]', 'command["nested.run"]'),
        ('command["a::b"]', 'command["a::b"]'),
        ('command["nested.exec"].run', "run"),
        ("a" * 41 + '.command["a-b"]', 'command["a-b"]'),
        ("a" * 41 + '::command["a::b"]', 'command["a::b"]'),
        ("LinkedInMDPClient._get_paged", "_get_paged"),
    ],
)
def test_comment_keeps_bracket_property_identity(qualname: str, label: str) -> None:
    m = large_dict(1)
    m["symbols"][0]["qualname"] = qualname
    block = comment.mermaid_block(m)
    expected = label.replace('"', "#quot;")
    assert f'["{expected}"]' in block
    assert comment.check_mermaid(block) == []


@pytest.mark.parametrize("special", ['"', "#", "<", ">"])
def test_comment_truncates_long_labels_at_complete_entities(special: str) -> None:
    proof = ROOT / "artifacts/e2e/long-mermaid-labels"
    proof.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, Any]] = []
    for length in range(45, 65):
        qualname = "x" * length + special + "y" * 50
        m = large_dict(1)
        m["symbols"][0]["qualname"] = qualname
        text = comment.render_comment(m)
        block = comment.mermaid_block(m)
        label = comment.mermaid_label(qualname)
        samples.append(
            {
                "qualname": qualname,
                "label": label,
                "comment": text,
                "errors": comment.check_mermaid(block),
            }
        )
    (proof / f"labels-{ord(special)}.json").write_text(json.dumps(samples, indent=2))
    assert all(not sample["errors"] for sample in samples), samples
    assert all(len(sample["label"]) <= comment.LABEL_LIMIT for sample in samples)
    assert all(sample["label"].endswith("…") for sample in samples)


def test_mermaid_label_fuzz() -> None:
    hostile = '" `backtick` <angle> [sq] (par) {brace} |pipe| #hash ;semi;\nnewline\x00\x07'
    label = comment.mermaid_label(hostile)
    assert "`" not in label and '"' not in label and "<" not in label and ">" not in label
    assert "\n" not in label and "\x00" not in label
    assert re.search(r"#(?!35;|quot;|lt;|gt;)", label) is None, label
    long_label = comment.mermaid_label("n" * 200)
    assert len(long_label) <= 60
    m = shop_dict()
    m["symbols"][2]["qualname"] = hostile
    block = comment.mermaid_block(m)
    assert comment.check_mermaid(block) == []


def test_grammar_gate_rejects_bad_diagram() -> None:
    assert comment.check_mermaid('flowchart LR\nn1["a"]\nn2["b"]\nn1 --> n2') == []
    assert comment.check_mermaid('flowchart LR\nn1["a`b"]') != []
    assert comment.check_mermaid('flowchart LR\nn1["say "hi""]') != []
    assert comment.check_mermaid("flowchart LR\nn1 --> n9") != []
    assert comment.check_mermaid("graph TD\nn1 --> n2") != []


# --- 12-node cap ---


def test_mermaid_node_cap_and_truncation_line() -> None:
    m = large_dict(20)
    ids = comment.select_nodes(m)
    assert len(ids) <= 12
    block = comment.mermaid_block(m)
    assert len(re.findall(r'n\d+\["', block)) <= 12
    assert comment.check_mermaid(block) == []
    text = comment.render_comment(m)
    assert "Showing 12 of 20 changed symbols. Full details: page.html" in text


def test_small_map_has_no_truncation_line() -> None:
    text = comment.render_comment(shop_dict())
    assert "Showing" not in text
    assert "Full map" not in text


# --- Card numbers equal a recomputation from map.json/brief ---


def recompute(m: dict[str, Any]) -> dict[str, object]:
    brief = m["brief"]
    changed = [s for s in m["symbols"] if s["status"] in ("added", "modified", "deleted")]
    test_paths = {f["path"] for f in brief["files"] if f["kind"] == "test"}
    test_symbols = {s["id"] for s in m["symbols"] if s["path"] in test_paths}
    callers = {
        e["target"]
        for e in m["edges"]
        if e["source"] in test_symbols and e["status"] != "removed" and e["resolution"] == "exact"
    }
    checks = brief.get("checks", [])
    passed = sum(1 for c in checks if c["state"] == "passed")
    return {
        "files": len(brief["files"]),
        "symbols": len(changed),
        "sites": sum(s["call_sites"] for s in changed),
        "tests": sum(1 for f in brief["files"] if f["kind"] == "test"),
        "ci": "no CI" if not checks else f"{passed}/{len(checks)}",
        "untested": sorted(
            s["id"]
            for s in changed
            if s["status"] != "deleted" and s["path"] not in test_paths and s["id"] not in callers
        ),
    }


@pytest.mark.parametrize("name", ["pr12", "pr17", "pr14"])
def test_card_numbers_equal_map_json_recomputation(name: str) -> None:
    m = load_map(name)
    stats = card.compute_stats(m)
    want = recompute(m)
    assert stats.files == want["files"]
    assert stats.symbols_changed == want["symbols"]
    assert stats.call_sites == want["sites"]
    assert stats.tests_touched == want["tests"]
    assert stats.ci_text == want["ci"]
    assert [u.id for u in card.untested(m)] == want["untested"]


def test_card_numbers_equal_shop_recomputation() -> None:
    m = shop_dict()
    stats = card.compute_stats(m)
    want = recompute(m)
    assert (stats.files, stats.symbols_changed, stats.call_sites) == (
        want["files"],
        want["symbols"],
        want["sites"],
    )
    assert [u.id for u in card.untested(m)] == want["untested"]


# --- Headline, look_first, risky ---


def test_headline_describes_the_result_instead_of_the_before_state() -> None:
    board = {
        "scenes": [
            {"type": "title", "say": ["The collector dropped timestamps."]},
            {"type": "outro", "l1": "Prospect rows now carry their creation timestamps."},
        ]
    }
    assert card.headline(shop_dict(), board=board) == (
        "Prospect rows now carry their creation timestamps."
    )


def test_headline_uses_the_shown_text_of_a_spoken_caption() -> None:
    m = shop_dict()
    spoken = {"show": "The AI step is new.", "speak": "The A.I. step is new."}
    board = {"scenes": [{"type": "title", "say": [spoken]}]}
    assert card.headline(m, board) == "The AI step is new."
    first = comment.render_comment(m, m["brief"], board).splitlines()[0]
    assert first == "# `The AI step is new.`"


def test_look_first_shows_three_tour_symbols_with_files() -> None:
    m = shop_dict()
    entries = card.look_first(m)
    assert len(entries) == 3
    for entry in entries:
        assert entry.name and entry.path


def test_test_only_symbols_do_not_claim_production_test_coverage() -> None:
    m: dict[str, Any] = {
        "symbols": [
            {
                "id": "tests/e2e.py::run",
                "qualname": "run",
                "path": "tests/e2e.py",
                "status": "added",
                "added": 10,
                "removed": 0,
                "call_sites": 0,
            }
        ],
        "edges": [],
        "brief": {"files": [{"path": "tests/e2e.py", "kind": "test"}]},
        "pr": "o/r#1",
        "head_sha": "abc",
    }
    text = comment.render_comment(m)
    assert "Every changed symbol has a direct test." not in text
    assert "No live production symbols changed." in text


def test_look_first_prefers_board_quoted_files() -> None:
    m: dict[str, Any] = {
        "symbols": [
            {
                "id": "s0",
                "qualname": "exercise",
                "path": "e2e.py",
                "status": "added",
                "added": 100,
                "removed": 0,
                "call_sites": 0,
            },
            {
                "id": "s1",
                "qualname": "read_table",
                "path": "collector.py",
                "status": "modified",
                "added": 1,
                "removed": 1,
                "call_sites": 0,
            },
        ],
        "edges": [],
        "brief": {"files": []},
    }
    assert [e.name for e in card.look_first(m)] == ["exercise", "read_table"]
    board = {"scenes": [{"type": "diff", "file": "collector.py", "lines": ["1"]}]}
    assert [e.name for e in card.look_first(m, None, 3, board)] == ["read_table", "exercise"]


@pytest.mark.parametrize("receipt", ["cite", "diff-string", "diff-object"])
def test_look_first_prefers_cited_symbol_over_busy_neighbors(receipt: str) -> None:
    m: dict[str, Any] = {
        "symbols": [
            {
                "id": "d::CarrierError",
                "qualname": "CarrierError",
                "path": "d.py",
                "status": "added",
                "added": 2,
                "removed": 0,
                "call_sites": 0,
                "span": [22, 23],
            },
            {
                "id": "d::build_carrier",
                "qualname": "build_carrier",
                "path": "d.py",
                "status": "added",
                "added": 11,
                "removed": 0,
                "call_sites": 0,
                "span": [46, 56],
            },
        ],
        "edges": [{"source": f"c{i}", "target": "d::CarrierError"} for i in range(12)],
        "brief": {"files": []},
    }
    m["symbols"].append(
        {
            "id": "d::prepare_all",
            "qualname": "prepare_all",
            "path": "d.py",
            "status": "modified",
            "added": 80,
            "removed": 0,
            "span": [70, 149],
        }
    )
    board = {
        "scenes": [
            {
                "type": "diff",
                "file": "d.py",
                "cite": [{"line": "d.py:46", "match": "build_carrier"}],
            }
        ]
    }
    scene = board["scenes"][0]
    if receipt != "cite":
        scene.pop("cite")
        scene["lines"] = ["46"] if receipt == "diff-string" else [{"ref": "46", "step": 1}]
    assert [e.name for e in card.look_first(m, None, 3, board)][0] == "build_carrier"


def test_look_first_orders_quoted_files_by_changed_lines_first() -> None:
    m: dict[str, Any] = {
        "symbols": [
            {
                "id": "i::build_list",
                "qualname": "build_list",
                "path": "i.py",
                "status": "modified",
                "added": 2,
                "removed": 0,
                "call_sites": 0,
            },
            {
                "id": "i::_helper",
                "qualname": "_helper",
                "path": "i.py",
                "status": "modified",
                "added": 30,
                "removed": 8,
                "call_sites": 0,
            },
        ],
        "edges": [
            {"source": "t::test_build", "target": "i::build_list"},
            {"source": "x::a", "target": "i::build_list"},
            {"source": "x::b", "target": "i::build_list"},
            {"source": "x::c", "target": "i::_helper"},
        ],
        "brief": {"files": [{"path": "t.py", "kind": "test"}]},
    }
    m["symbols"].append(
        {
            "id": "t::test_build",
            "qualname": "test_build",
            "path": "t.py",
            "status": "added",
            "added": 5,
            "removed": 0,
            "call_sites": 0,
        }
    )
    board = {"scenes": [{"type": "diff", "file": "i.py"}]}
    assert [e.name for e in card.look_first(m, None, 3, board)] == ["_helper", "build_list"]


def test_look_first_falls_back_to_quoted_file_without_symbols() -> None:
    m: dict[str, Any] = {
        "symbols": [
            {
                "id": "e::exercise",
                "qualname": "exercise",
                "path": "e.py",
                "status": "added",
                "added": 18,
                "removed": 0,
                "call_sites": 0,
            },
        ],
        "edges": [],
        "brief": {
            "files": [
                {"path": "c.py", "kind": "code", "added": 1, "removed": 1},
                {"path": "e.py", "kind": "code", "added": 18, "removed": 0},
            ]
        },
    }
    board = {"scenes": [{"type": "diff", "file": "c.py"}]}
    entries = card.look_first(m, None, 3, board)
    assert entries[0].path == "c.py"
    assert entries[0].name != "exercise"


def test_risky_surfaces_round_robin_reasons() -> None:
    files = [
        {"path": ".github/workflows/a.yml", "sensitive": "CI workflow"},
        {"path": ".github/workflows/b.yml", "sensitive": "CI workflow"},
        {"path": "src/a.py", "sensitive": "external calls"},
        {"path": "src/b.py", "sensitive": "external calls"},
    ]
    m: dict[str, Any] = {"symbols": [], "edges": [], "brief": {"files": files}}
    assert [(r.path, r.reason) for r in card.risky(m)] == [
        (".github/workflows/a.yml", "CI workflow"),
        ("src/a.py", "external calls"),
        (".github/workflows/b.yml", "CI workflow"),
        ("src/b.py", "external calls"),
    ]


# --- Comment order, span(), Mermaid never via span() ---


def test_comment_part_order_and_span() -> None:
    m = shop_dict()
    text = comment.render_comment(m)
    assert text.startswith("# ")
    order = [
        "No infographic in this build.",
        "```mermaid",
        "Look here first",
        "Risky",
        "Direct test-call evidence",
        m["head_sha"][:12],
    ]
    positions = [text.find(part) for part in order]
    assert all(p >= 0 for p in positions), positions
    assert positions == sorted(positions), positions
    fence = text.split("```mermaid")[1].split("```")[0]
    assert "`" not in fence, "Mermaid labels never go through span()"
    body = text.split("```")[2]
    assert re.search(r"`[^`\n]+`", body) is not None, "PR strings use span()"


def test_comment_risky_and_mismatches_come_from_brief() -> None:
    m = shop_dict()
    text = comment.render_comment(m)
    assert ".github/workflows/ci.yml" in text
    assert "CI workflow" in text


# --- Docs-only PR ---


def test_docs_only_pr_gives_valid_comment() -> None:
    stats = card.compute_stats(DOCS_ONLY)
    assert (stats.symbols_changed, stats.call_sites, stats.tests_touched) == (0, 0, 0)
    text = comment.render_comment(DOCS_ONLY)
    assert "No code symbols changed" in text
    block = comment.mermaid_block(DOCS_ONLY)
    assert comment.check_mermaid(block) == []
    assert "```mermaid" not in text


PATCH = ".yarn/patches/react-modal-sheet-npm-5.6.0-f2ff243f4a.patch"


def crowded_card_map() -> dict[str, Any]:
    rows = [
        ("noteCommand.multicursor.onComplete", "src/commands/note.ts", "added"),
        ("openCommandCenterCommand.exec", "src/commands/openCommandCenter.ts", "modified"),
        ("CommandCenter", "src/components/CommandCenter/CommandCenter.tsx", "modified"),
    ]
    symbols = [
        {
            "id": f"{path}::{name}",
            "qualname": name,
            "path": path,
            "kind": "function",
            "status": status,
            "span": [1, 9],
            "base_span": [1, 9],
            "added": 3,
            "removed": 0,
            "hunks": [],
            "call_sites": 0,
        }
        for name, path, status in rows
    ]
    code = [
        {"path": path, "kind": "code", "added": 3, "removed": 0, "named": True, "sensitive": None}
        for _, path, _ in rows
    ]
    return {
        "pr": "cybersemics/em#5756",
        "url": None,
        "title": "Note closes the Command Center on touch.",
        "author": "Copilot",
        "base_sha": "9e2db12" + "0" * 33,
        "head_sha": "3755cd396c00" + "0" * 28,
        "brief": {
            "files": [
                {
                    "path": PATCH,
                    "kind": "code",
                    "added": 18,
                    "removed": 0,
                    "named": False,
                    "sensitive": "dependency patch",
                },
                {
                    "path": "yarn.lock",
                    "kind": "opaque",
                    "added": 9,
                    "removed": 0,
                    "named": False,
                    "sensitive": "dependency lockfile",
                },
                *code,
            ],
            "checks": [{"name": "Test", "state": "passed"}],
            "mismatches": [],
            "look_first": [],
        },
        "files": [
            {"path": PATCH, "language": None, "kind": "code"},
            *({"path": path, "language": "typescript", "kind": "code"} for _, path, _ in rows),
        ],
        "symbols": symbols,
        "edges": [],
        "tour": [],
    }


def test_analysis_limits_keep_the_evidence_sentence_and_every_path() -> None:
    m = crowded_card_map()
    paths = [
        f"internal/compose/structured/errors/package_{i}_with_a_long_name.go" for i in range(6)
    ]
    m["files"] += [{"path": path, "language": None, "kind": "code"} for path in paths]
    m["brief"]["files"] += [
        {"path": path, "kind": "code", "added": 1, "removed": 0, "named": False, "sensitive": None}
        for path in paths
    ]
    text = comment.render_comment(m)
    lead = "No direct test evidence in this map for any live changed production symbol."
    section = text.split("## Direct test-call evidence", 1)[1]
    assert lead in section
    assert "incomplete for 7 files" in section
    for path in [PATCH, *paths]:
        assert f"`{path}`" in section, path
    assert "…" not in section


@pytest.mark.parametrize(
    ("states", "value"),
    [
        ([], "no CI"),
        (["failed", "passed"], "1/2"),
        (["pending"], "0/1"),
        (["passed"], "1/1"),
    ],
)
def test_ci_stats_follow_check_state(states: list[str], value: str) -> None:
    m = shop_dict()
    m["brief"]["checks"] = [{"name": f"c{i}", "state": state} for i, state in enumerate(states)]
    assert card.compute_stats(m).ci_text == value
    assert "CI no CI" not in comment.render_comment(m)
