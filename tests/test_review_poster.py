"""Editorial review poster: PR data, scene pairing, and offline OCR gate."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from xplico.explainer.review import review
from xplico.presentation import review_graphic
from xplico.presentation.infographic import gate


def _file(
    path: str,
    kind: str,
    added: int,
    removed: int,
    *lines: int,
    sensitive: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    hunks = [
        {
            "old_start": lines[0] if lines else 1,
            "new_start": lines[0] if lines else 1,
            "lines": [
                {"op": "+", "old": None, "new": number, "text": f"line {number}"}
                for number in lines
            ],
        }
    ]
    file = {
        "path": path,
        "kind": kind,
        "status": "modified",
        "added": added,
        "removed": removed,
        "hunks": hunks,
    }
    brief = {"path": path, "kind": kind, "added": added, "removed": removed}
    if sensitive:
        brief["sensitive"] = sensitive
    return file, brief


def _map(files: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    return {
        "pr": "acme/widget#7",
        "title": "Change a widget",
        "author": "ann",
        "base_sha": "1" * 40,
        "head_sha": "2" * 40,
        "files": [file for file, _ in files],
        "symbols": [],
        "edges": [],
        "brief": {"files": [brief for _, brief in files]},
    }


def _groups(groups: list[tuple[str, str]], arrows: list[tuple[str, str]]) -> dict[str, Any]:
    ids = {title: f"g{index}" for index, (title, _) in enumerate(groups)}
    return {
        "type": "groups",
        "groups": [
            {
                "id": ids[title],
                "title": title,
                "sub": sub,
                "items": [{"id": ids[title] + "_item", "text": sub}],
            }
            for title, sub in groups
        ],
        "cues": [
            {"do": "arrow", "from": ids[first], "to": ids[second]} for first, second in arrows
        ],
    }


def _uv_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    files = [
        _file("Cargo.lock", "generated", 2, 0, sensitive="dependency lockfile"),
        _file("crates/uv-fs/src/link.rs", "code", 224, 25, 212),
        _file("crates/uv-install-wheel/src/linker.rs", "code", 1, 0, 291),
        _file(
            "crates/uv-install-wheel/Cargo.toml",
            "config",
            1,
            1,
            24,
            sensitive="dependency manifest",
        ),
        _file("crates/uv-fs/Cargo.toml", "config", 3, 0, 61, sensitive="dependency manifest"),
        _file("crates/uv-threads/src/lib.rs", "code", 11, 2, 58),
    ]
    m = _map(files)
    titles = [
        ("Wheel install", "Parallel flag sets link_dir"),
        ("Split subtrees", "Queue new first-level dirs"),
        ("Rayon workers", "Share siblings in one scope"),
    ]
    scene1 = _groups(
        titles,
        [("Wheel install", "Split subtrees"), ("Split subtrees", "Rayon workers")],
    )
    scene1["review_question"] = "Do workers link fresh subdirectories in parallel?"
    scene1["cite"] = [{"line": "crates/uv-fs/src/link.rs:212", "match": "parallel"}]
    board = {
        "scenes": [
            {"type": "title", "say": ["Installs split into parallel subtree links."]},
            scene1,
            {
                "type": "list",
                "review_question": "Does uv-install-wheel opt into parallel traversal?",
                "items": [
                    {
                        "text": ".with_parallel_traversal()",
                        "cite": "crates/uv-install-wheel/src/linker.rs:291",
                    },
                    {
                        "text": 'features = ["rayon"]',
                        "cite": "crates/uv-install-wheel/Cargo.toml:24",
                    },
                    {
                        "text": 'rayon = ["dep:rayon", "dep:uv-threads"]',
                        "cite": "crates/uv-fs/Cargo.toml:61",
                    },
                ],
            },
            {
                "type": "list",
                "review_question": "When does Rayon link subtrees in parallel?",
                "items": [{"text": "RAYON_INIT", "cite": "crates/uv-threads/src/lib.rs:58"}],
            },
            {"type": "outro", "l1": "Wheel subdirectories link in parallel."},
        ]
    }
    return m, board


def _flask_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    files = [
        _file(".github/workflows/tests.yaml", "config", 1, 2, 30, sensitive="CI workflow"),
        _file("pyproject.toml", "config", 4, 10, 22, sensitive="dependency manifest"),
        _file("tests/test_appctx.py", "test", 11, 17, 247),
        _file("tests/test_json_tag.py", "test", 2, 2, 24),
        _file("docs/installation.rst", "docs", 1, 1, 8),
        _file("uv.lock", "opaque", 40, 389, sensitive="dependency lockfile"),
    ]
    m = _map(files)
    scene1 = _groups(
        [
            ("Python 3.10", "CI and metadata allow 3.10"),
            ("Python 3.11", "CI and metadata require 3.11"),
            ("Simplified code", "Compatibility branches disappear"),
        ],
        [("Python 3.10", "Python 3.11"), ("Python 3.11", "Simplified code")],
    )
    scene1["groups"][0].update({"id": "before", "tone": "problem"})
    scene1["groups"][1].update({"id": "after", "tone": "change"})
    scene1["groups"][2].update({"id": "proof", "tone": "proof"})
    scene1["cues"] = [
        {"do": "arrow", "from": "before", "to": "after", "label": "Raise floor", "tone": "change"},
        {"do": "arrow", "from": "after", "to": "proof", "label": "Drop branches", "tone": "proof"},
    ]
    scene1["review_question"] = "Does Flask still support Python 3.10?"
    scene1["cite"] = [
        {"line": "pyproject.toml:22", "match": "requires-python"},
        {"line": ".github/workflows/tests.yaml:30", "match": "python"},
    ]
    board = {
        "scenes": [
            {"type": "title", "say": ["Python 3.11 becomes the floor."]},
            scene1,
            {
                "type": "list",
                "review_question": "Do tests now expect ExceptionGroup and UTC directly?",
                "items": [
                    {
                        "text": "with pytest.raises(ExceptionGroup",
                        "cite": "tests/test_appctx.py:247",
                    },
                    {"text": "datetime.now(tz=UTC)", "cite": "tests/test_json_tag.py:24"},
                    {
                        "text": "Flask supports Python 3.11 and newer",
                        "cite": "docs/installation.rst:8",
                    },
                ],
            },
            {"type": "outro", "l1": "Flask now requires Python 3.11."},
        ]
    }
    return m, board


def test_uv_question_pairs_with_its_own_scene_source_and_cited_questions_come_first() -> None:
    m, board = _uv_inputs()
    info = review_graphic.brief(m, board, review(board, m))
    panels = [line.text for line in info.lines if line.role == "panel"]
    rows = [line.text for line in info.lines if line.role == "row"]
    assert panels == [
        "Do workers link fresh subdirectories in parallel?",
        "Does uv-install-wheel opt into parallel traversal?",
        "When does Rayon link subtrees in parallel?",
    ]
    assert rows == ["link.rs:212", "linker.rs:291", "lib.rs:58"]
    text = "\n".join(line.text for line in info.lines)
    assert "Inspect dependency lockfile" not in text
    assert "Cargo.lock" not in text


def test_flask_list_question_pairs_with_its_first_cited_test_and_cited_workflow_is_not_uncited() -> (
    None
):
    m, board = _flask_inputs()
    info = review_graphic.brief(m, board, review(board, m))
    panels = [line.text for line in info.lines if line.role == "panel"]
    rows = [line.text for line in info.lines if line.role == "row"]
    assert panels == [
        "Does Flask still support Python 3.10?",
        "Do tests now expect ExceptionGroup and UTC directly?",
    ]
    assert rows == ["pyproject.toml:22", "test_appctx.py:247"]
    assert "Inspect CI workflow" not in panels
    assert "tests.yaml" not in rows


def test_duplicate_basenames_keep_their_parent_path_in_review_evidence() -> None:
    files = [
        _file("crates/alpha/Cargo.toml", "config", 1, 0, 24),
        _file("crates/beta/Cargo.toml", "config", 1, 0, 24),
    ]
    m = _map(files)
    board = {
        "scenes": [
            {
                "type": "list",
                "review_question": "Does beta enable the parallel feature?",
                "items": [
                    {"text": "features", "cite": "crates/beta/Cargo.toml:24"},
                    {"text": "other", "cite": "crates/alpha/Cargo.toml:24"},
                ],
            },
            {"type": "outro", "l1": "Both manifests change."},
        ]
    }
    info = review_graphic.brief(m, board, review(board, m))
    rows = [line.text for line in info.lines if line.role == "row"]
    assert rows == ["beta/Cargo.toml:24"]


def test_fallback_stats_count_blank_added_and_removed_lines() -> None:
    file, brief = _file("src/a.py", "code", 2, 2, 10)
    file.pop("added")
    file.pop("removed")
    file["hunks"][0]["lines"] = [
        {"op": "+", "old": None, "new": 1, "text": "line 1"},
        {"op": "+", "old": None, "new": 2, "text": ""},
        {"op": "-", "old": 1, "new": None, "text": "old"},
        {"op": "-", "old": 2, "new": None, "text": "  "},
    ]
    m = _map([(file, brief)])
    board = {"scenes": [{"type": "outro", "l1": "A blank line still counts."}]}
    info = review_graphic.brief(m, board, review(board, m))
    subtitle = [line.text for line in info.lines if line.role == "subtitle"]
    assert subtitle == ["1 changed file · 2 lines added · 2 lines removed"]


def test_poster_draws_pr_stats_ratio_structure_and_coverage_bar() -> None:
    files = [
        _file("src/a.py", "code", 5, 2, 10),
        _file("tests/test_a.py", "test", 2, 3, 4),
    ]
    m = _map(files)
    scene = _groups(
        [("Input", "One value"), ("Output", "Two values")],
        [("Input", "Output")],
    )
    scene["review_question"] = "Does a change the widget?"
    scene["cite"] = [{"line": "src/a.py:10", "match": "widget"}]
    board = {
        "scenes": [
            scene,
            {"type": "outro", "l1": "A changes to a widget."},
        ]
    }
    info = review_graphic.brief(m, board, review(board, m))
    subtitle = [line.text for line in info.lines if line.role == "subtitle"]
    assert subtitle == ["2 changed files · 7 lines added · 5 lines removed"]
    html = review_graphic.render_html(info)
    plain = re.sub(r"<[^>]*>", "", html)
    assert 'class="stats"' in html
    assert "2 changed files" in plain and "7 lines added" in plain and "5 lines removed" in plain
    assert 'class="ratio"' in html
    assert 'style="width:58.3%"' in html and 'style="width:41.7%"' in html
    assert 'class="stack n2"' in html
    assert html.count('<article class="layer ') == 2
    assert 'class="connector arrow"' in html
    assert 'class="review"' in html
    assert html.count('class="evidence"') == 1
    assert "<b>Does a change the widget?</b>" in html
    assert "<code>a.py:10</code>" in html
    assert 'class="coverage-bar"' in html
    assert 'style="width:50.0%"' in html
    assert '<span class="num">1</span>' in html
    assert '<span class="num">2</span>' in html


def test_flask_poster_renders_before_after_comparison_and_passes_ocr(tmp_path: Path) -> None:
    m, board = _flask_inputs()
    info = review_graphic.brief(m, board, review(board, m))
    assert info.layout == "binary-comparison"
    legends = [line.text for line in info.lines if line.role == "legend"]
    assert legends == ["Before and after"]
    assert [(r.source, r.target) for r in info.relations] == [("Python 3.10", "Python 3.11")]
    panels = [line.text for line in info.lines if line.role == "panel"]
    assert panels == [
        "Does Flask still support Python 3.10?",
        "Do tests now expect ExceptionGroup and UTC directly?",
    ]
    rows = [line.text for line in info.lines if line.role == "row"]
    assert rows == ["pyproject.toml:22", "test_appctx.py:247"]
    text = "\n".join(line.text for line in info.lines)
    assert "Inspect dependency lockfile" not in text
    assert "uv.lock" not in text
    html = review_graphic.render_html(info)
    assert 'class="structure compare"' in html
    assert 'class="compare-pair"' in html
    assert 'class="compare-mark arrow"' in html
    assert html.count('compare-card"') == 2
    assert html.count('compare-strip"') == 1
    assert 'class="connector arrow"' not in html
    assert "One path through the change" not in html
    png = tmp_path / "flask-poster.png"
    review_graphic.draw(info, png)
    assert png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    decision = gate(png, info)
    assert decision.verdict == "pass", (decision.missing, decision.invented)
    assert not decision.missing
    assert not decision.invented
    relations = decision.detail.get("relations") or []
    assert [(relation["from"], relation["to"]) for relation in relations] == [
        ("Python 3.10", "Python 3.11")
    ]
    assert all(relation["drawn"] for relation in relations), relations


def test_poster_omits_uncited_risk_filler_and_renders_only_grounded_questions() -> None:
    files = [
        _file("src/a.py", "code", 2, 0, 10),
        _file("uv.lock", "opaque", 10, 0, sensitive="dependency lockfile"),
        _file("infra/main.tf", "config", 1, 0, sensitive="Docker or infrastructure"),
    ]
    m = _map(files)
    board = {
        "scenes": [
            {
                "type": "groups",
                "review_question": "Does a change a?",
                "cite": [{"line": "src/a.py:10", "match": "line 10"}],
                "groups": [{"id": "left", "title": "Input", "sub": "One", "items": []}],
            },
            {
                "type": "list",
                "heading": "Checks",
                "items": [{"text": "x", "cite": "src/a.py:10"}],
            },
        ]
    }
    info = review_graphic.brief(m, board, review(board, m))
    panels = [line.text for line in info.lines if line.role == "panel"]
    rows = [line.text for line in info.lines if line.role == "row"]
    assert panels == ["Does a change a?"]
    assert rows == ["a.py:10"]
    text = "\n".join(line.text for line in info.lines)
    assert "Inspect dependency lockfile" not in text
    assert "Inspect Docker or infrastructure" not in text
    assert "uv.lock" not in text and "main.tf" not in text
    assert "Does the change match the stated behavior?" not in text


def test_cited_scene_without_question_renders_no_generic_prompt() -> None:
    m = _map([_file("src/a.py", "code", 1, 0, 10)])
    board = {
        "scenes": [
            {
                "type": "groups",
                "cite": [{"line": "src/a.py:10", "match": "line 10"}],
                "groups": [{"id": "g", "title": "Input", "sub": "One", "items": []}],
            }
        ]
    }
    info = review_graphic.brief(m, board, review(board, m))
    panels = [line.text for line in info.lines if line.role == "panel"]
    rows = [line.text for line in info.lines if line.role == "row"]
    text = "\n".join(line.text for line in info.lines)
    assert panels == [] and rows == []
    assert "No changed source lines cited" in text
    assert "Does the change match the stated behavior?" not in text
    assert "Inspect " not in text
