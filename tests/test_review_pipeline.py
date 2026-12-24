from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

from xplico.explainer.review import review
from xplico.presentation import diagram, review_graphic


def test_leading_test_input_finds_adapter_instead_of_incidental_alias(tmp_path: Path) -> None:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    (tmp_path / "loader.py").write_text("config = {}\n")
    git("add", "loader.py")
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    (tmp_path / "loader.py").write_text('config = {}\nif key == "format_x":\n    adapt()\n')
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qam", "head")
    source = {
        "base_sha": base,
        "head_sha": git("rev-parse", "HEAD"),
        "files": [
            {"path": "loader.py", "kind": "opaque", "hunks": []},
            {
                "path": "alias.py",
                "kind": "code",
                "hunks": [{"lines": [{"op": "+", "new": 4, "text": "Alias = Other"}]}],
            },
            {
                "path": "mapping.rs",
                "kind": "code",
                "hunks": [{"lines": [{"op": "+", "new": 9, "text": '("format_x", "existing")'}]}],
            },
            {
                "path": "test_loader.py",
                "kind": "test",
                "hunks": [{"lines": [{"op": "+", "new": 6, "text": "def test_format_x():"}]}],
            },
        ],
    }
    board = {
        "reading": [{"say": "Loader converts format_x", "units": ["loader.py"]}],
        "scenes": [
            {
                "type": "groups",
                "groups": [{"title": "Loader"}],
                "cite": [
                    {"line": "test_loader.py:6", "match": "format_x"},
                    {"line": "alias.py:4", "match": "Alias"},
                    {"line": "mapping.rs:9", "match": "existing"},
                ],
            }
        ],
    }
    stop = review(board, source, tmp_path).stops[0]
    assert (stop.path, stop.line, stop.tests) == ("loader.py", 2, (("test_loader.py", 6),))
    assert any(line["text"] == "    adapt()" for line in stop.excerpt)
    assert review(board, source).stops == ()
    assert review(board, source, tmp_path / "missing").stops == ()
    summary = {
        "type": "list",
        "items": [
            {"cite": "test_loader.py:6", "text": "test_format_x"},
            {"cite": "mapping.rs:9", "text": "mapping preserves aliases"},
        ],
    }
    assert review({"scenes": [summary]}, source).stops[0].tests == ()


def test_only_selected_component_contributes_related_tests() -> None:
    def file(path: str, kind: str, *lines: str) -> dict[str, object]:
        return {
            "path": path,
            "kind": kind,
            "hunks": [
                {"lines": [{"op": "+", "new": i, "text": text} for i, text in enumerate(lines, 1)]}
            ],
        }

    source = {
        "files": [
            file("scores.py", "code", "def score():", "import sparse_layout"),
            file("gate.py", "code", "def gate():"),
            file("test_gate.py", "test", "assert gate()"),
            file("test_scores.py", "test", "def test_sparse_layout_matches_reference():"),
        ],
        "symbols": [{"path": "gate.py", "qualname": "gate"}],
    }
    scene = {
        "type": "groups",
        "cite": [
            {"line": "scores.py:1", "match": "score"},
            {"line": "scores.py:2", "match": "sparse_layout"},
            {"line": "gate.py:1", "match": "gate"},
        ],
    }
    tests = {
        "type": "list",
        "items": [{"cite": "test_scores.py:1", "text": "test_sparse_layout_matches_reference"}],
    }
    assert review({"scenes": [scene, tests]}, source).stops[0].tests == (("test_scores.py", 1),)
    assert review({"scenes": [scene]}, source).stops[0].tests == ()


def test_overview_follows_cues_and_only_shows_grounded_questions() -> None:
    source = {
        "title": "Handle retries",
        "files": [
            {"path": "queue.py", "hunks": [{"lines": [{"op": "+", "new": 11, "text": "retry()"}]}]},
            {"path": "infra/main.tf", "sensitive": "Docker or infrastructure"},
        ],
    }
    board = {
        "scenes": [
            {
                "type": "groups",
                "review_question": "Do workers retry queued jobs?",
                "cite": [{"line": "queue.py:11", "match": "retry"}],
                "groups": [
                    {"id": "b", "title": "Worker", "sub": "Runs the job", "items": []},
                    {"id": "a", "title": "Queue", "sub": "Holds jobs", "items": [{"id": "job"}]},
                    {"id": "c", "title": "Archive", "sub": "Stores results", "items": []},
                ],
                "cues": [{"do": "arrow", "from": "job", "to": "b", "label": "retry"}],
            },
            {"type": "outro", "l1": "Workers retry jobs."},
        ],
    }
    info = review_graphic.brief(source, board, review(board, source))
    assert [(r.source, r.target) for r in info.relations] == [("Queue", "Worker")]
    text = "\n".join(line.text for line in info.lines)
    assert "Partial coverage" in text and "1 of 2 changed files" in text
    assert "Docker or infrastructure" not in text
    assert "infra/main.tf" not in text
    assert "Inspect " not in text
    assert "queue.py:11" in text
    assert "Do workers retry queued jobs?" in text
    assert "safe" not in text.lower()


def test_overview_shows_the_grounded_input_literal(tmp_path: Path) -> None:
    from xplico.presentation.infographic import gate

    scene = {
        "type": "groups",
        "groups": [
            {
                "id": "request",
                "title": "Range",
                "sub": "After · Suffix",
                "items": [{"id": "header", "text": "bytes=-0", "ground": "bytes=-0"}],
            }
        ],
    }
    board = {"scenes": [scene]}
    source = {"title": "Reject a zero suffix", "files": []}
    info = review_graphic.brief(source, board, review(board, source))
    assert any("bytes=-0" in line.text for line in info.lines)
    png = tmp_path / "overview.png"
    review_graphic.draw(info, png)
    assert gate(png, info).verdict == "pass"


def test_local_evidence_paths_render_exact_punctuation_and_pass_ocr(tmp_path: Path) -> None:
    # Regression: visible paths must keep exact punctuation. Tesseract splits the
    # path below the confidence floor in most modes, so the strict gate must still
    # accept the real fixture through coverage from the whole-token read.
    import pytest

    from xplico.presentation.infographic import (
        BriefLine,
        InfographicBrief,
        read_modes,
        score_ocr,
        tesseract_version,
    )

    if not tesseract_version():
        pytest.skip("Tesseract is unavailable")
    info = InfographicBrief(
        "Discount codes now apply at checkout, before tax.",
        (
            BriefLine("headline", "Discount codes now apply at checkout, before tax."),
            BriefLine("label", "Where to review"),
            BriefLine("panel", "Inspect CI workflow"),
            BriefLine("row", ".github/workflows/ci.yml"),
            BriefLine("panel", "Verify apply_discount"),
            BriefLine("row", "cart.py:14  with  test_cart.py:9"),
            BriefLine("footer", "Partial coverage · Scenes cite 7 of 8 changed files"),
            BriefLine("note", "Generated locally by Xplico"),
        ),
        mode="review",
    )
    rendered = review_graphic.render_html(info)
    assert "<code>.github/workflows/ci.yml</code>" in rendered
    assert "<code>cart.py:14 with test_cart.py:9</code>" in rendered
    assert ". github" not in rendered
    assert "cart . py" not in rendered
    png = tmp_path / "evidence.png"
    review_graphic.draw(info, png)
    reads, failed = read_modes(png)
    assert not failed
    decision = score_ocr(tuple(reads), info)
    assert decision.verdict == "pass"
    assert not decision.missing
    assert not decision.invented


def test_helper_call_links_the_first_test_that_uses_it() -> None:
    source = {
        "files": [
            {
                "path": "app.py",
                "kind": "code",
                "hunks": [
                    {
                        "lines": [
                            {"op": "+", "new": 1, "text": "class Renderer:"},
                        ]
                    }
                ],
            },
            {
                "path": "test_app.py",
                "kind": "test",
                "hunks": [
                    {
                        "lines": [
                            {"op": "+", "new": 4, "text": "    return Renderer()"},
                            {"op": "+", "new": 6, "text": "def test_other():"},
                            {"op": "+", "new": 9, "text": "def test_native_tokens():"},
                            {"op": "+", "new": 10, "text": "    assert build().tokens()"},
                        ]
                    }
                ],
            },
        ],
        "symbols": [
            {"path": "app.py", "qualname": "Renderer"},
            {"path": "test_app.py", "qualname": "build", "span": [3, 4], "id": "helper"},
            {
                "path": "test_app.py",
                "qualname": "test_native_tokens",
                "span": [9, 10],
                "id": "test",
            },
        ],
        "edges": [{"source": "test", "target": "helper", "resolution": "exact", "status": "added"}],
    }
    board = {"scenes": [{"type": "groups", "cite": [{"line": "app.py:1", "match": "Renderer"}]}]}
    assert review(board, source).stops[0].tests == (("test_app.py", 9),)


def test_overview_without_source_or_flow_does_not_invent_evidence() -> None:
    board = {"scenes": [{"type": "title", "say": ["Read the new guide."]}]}
    source = {"title": "Update docs", "files": [{"path": "guide.txt"}]}
    info = review_graphic.brief(source, board, review(board, source))
    assert not info.relations
    assert "Read the new guide." in [line.text for line in info.lines]
    assert any("No changed source lines cited" in line.text for line in info.lines)


def test_related_test_requires_a_matching_call_and_uses_the_changed_line() -> None:
    def file(path: str, kind: str, text: str) -> dict[str, object]:
        return {
            "path": path,
            "kind": kind,
            "hunks": [{"lines": [{"op": "+", "new": 7, "text": text}]}],
        }

    board = {
        "scenes": [
            {
                "type": "groups",
                "cite": [
                    {"line": "app.py:7", "match": "parse_message"},
                    {"line": "lib.py:7", "match": "float32"},
                ],
            }
        ]
    }
    plan = review(
        board,
        {
            "symbols": [{"path": "app.py", "qualname": "parse_message"}],
            "files": [
                file("app.py", "code", "def parse_message():"),
                file("lib.py", "code", "dtype = float32"),
                file("other.py", "test", "assert reparse_message().float32()"),
                file("test.py", "test", "assert parse_message()"),
            ],
        },
    )
    assert plan.stops[0].tests == (("test.py", 7),)
    assert plan.cited == 2 and plan.total == 4


def test_input_source_handles_empty_refs_without_index_error() -> None:
    from xplico.explainer.review import _input_source

    board: dict[str, object] = {"reading": [], "scenes": []}
    source: dict[str, object] = {"files": []}
    scene = {
        "type": "groups",
        "groups": [{"title": "Loader"}],
        "cite": [{"line": "missing.py:1", "match": "adapt"}],
    }
    assert _input_source(board, source, None, scene, {}, {}, []) is None


def test_opaque_file_excerpt_carries_syntax_tokens_in_rendered_page(tmp_path: Path) -> None:
    from xplico.explainer.page import render_page

    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init", "-q")
    (repo / "config.py").write_text("from typing import Any\n\nconfig = {}\n")
    git("add", "config.py")
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    (repo / "config.py").write_text(
        "from typing import Any\n\n"
        "def resolve(args: tuple[Any, ...]) -> Any:\n"
        '    if args[0] == "format_x":\n'
        "        key_arg, val_arg = args[0], Any\n"
        "        return key_arg, val_arg\n"
        "    return None\n"
    )
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qam", "head")
    head = git("rev-parse", "HEAD")
    source = {
        "pr": "org/repo#29",
        "title": "Resolve opaque config",
        "author": "alice",
        "base_sha": base,
        "head_sha": head,
        "files": [
            {"path": "config.py", "kind": "opaque", "added": 5, "removed": 1, "hunks": []},
            {
                "path": "test_config.py",
                "kind": "test",
                "added": 1,
                "removed": 0,
                "hunks": [{"lines": [{"op": "+", "new": 6, "text": "def test_format_x():"}]}],
            },
        ],
    }
    board = {
        "header": "Resolve opaque config",
        "reading": [{"say": "Loader converts format_x", "units": ["config.py"]}],
        "scenes": [
            {
                "type": "groups",
                "start": 0.0,
                "end": 4.0,
                "fade": [3.5, 4.0],
                "say": ["Loader converts format_x."],
                "sentences": [{"t": 0.0, "end": 3.5, "show": "Loader converts format_x."}],
                "groups": [{"id": "g1", "col": 0, "title": "Loader", "items": []}],
                "cues": [],
                "cite": [{"line": "test_config.py:6", "match": "format_x"}],
            }
        ],
    }
    out = tmp_path / "out"
    html_text = render_page(board, source, out, 4.0, has_video=False, git_dir=str(repo))
    assert "<section id='priorities'>" in html_text
    priorities_html = html_text.split("<section id='priorities'>", 1)[1].split("</section>", 1)[0]
    assert "<span class='t-k'>def</span>" in priorities_html
    assert "<span class='t-t'>Any</span>" in priorities_html
    assert "<span class='t-n'>0</span>" in priorities_html
    assert "<span class='t-k'>=</span>" in priorities_html
    assert html_text.index("id='stage'") < html_text.index("id='priorities'")
    assert "<details class='pr-code'>" in priorities_html


def test_local_review_bundle(tmp_path: Path) -> None:
    board = Path(__file__).parent / "data/boards/shop.json"
    command = [
        sys.executable,
        "-m",
        "xplico.cli",
        "explain",
        "--source",
        "fixture:shop",
        "--store",
        str(tmp_path / "store"),
        "--out",
        str(tmp_path / "out"),
        "--board",
        str(board),
        "--voice",
        "none",
        "--infographic",
        "local",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    out = Path(json.loads(result.stdout)["out"])
    run = json.loads((out / "run.json").read_text())
    source = json.loads((out / "map.json").read_text())
    assert run["look"] == "stripe-editorial"
    info = run["infographic"]
    assert info["verdict"] == "pass"
    assert (
        info["published_sha256"]
        == hashlib.sha256((out / "infographic.png").read_bytes()).hexdigest()
    )
    rgb = diagram.decode_rgb(out / "infographic.png")
    assert rgb is not None
    pixels = np.rint(rgb * 255).astype(np.uint8).reshape(-1, 3)
    approved_palette = (
        "#ffffff",
        "#f6f9fc",
        "#e3e8ee",
        "#cbd5e1",
        "#0a2540",
        "#273951",
        "#596980",
        "#635bff",
        "#0b4f8a",
        "#f0f7ff",
    )
    for color in approved_palette:
        expected = tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))
        count = int(np.all(pixels == expected, axis=1).sum())
        assert count > 100, (color, count)
    brief = json.loads((out / "infographic/brief.json").read_text())
    assert any("changed files" in line["text"] for line in brief["lines"])
    text = "\n".join(line["text"] for line in brief["lines"])
    assert "Discount codes now apply at checkout, before tax." in text
    assert "subtotal only" in text and "discount plus tax" in text
    assert "CI workflow" not in text and "ci.yml" not in text
    assert "Does the change match the stated behavior?" not in text
    assert "No changed source lines cited" in text
    assert not brief["relations"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto((out / "page.html").as_uri())
        first = page.locator("#priorities article").first
        assert page.evaluate(
            "document.getElementById('stage').compareDocumentPosition("
            "document.getElementById('priorities')) & Node.DOCUMENT_POSITION_FOLLOWING"
        )
        fold = first.locator("details.pr-code")
        assert fold.count() == 1
        assert fold.get_attribute("open") is None
        fold.locator("summary").click()
        assert first.locator("tr.hk-add").first.is_visible()
        assert "apply_discount" in first.inner_text()
        assert (first.locator("tr.hk-del a").first.get_attribute("href") or "").startswith(
            f"https://github.com/{source['pr'].split('#')[0]}/blob/{source['base_sha']}/"
        )
        test = first.get_by_role("link", name="tests/test_cart.py:9")
        assert (test.get_attribute("href") or "").endswith(
            f"/blob/{source['head_sha']}/tests/test_cart.py#L9"
        )
        first.locator("button").click()
        assert page.locator("#counter").inner_text().startswith("Scene 2 ")
        page.screenshot(path=str(out / "review.png"))
        browser.close()


def test_system_view_requires_a_behavior_question_for_cited_source() -> None:
    import pytest

    source = {
        "title": "Retry jobs",
        "files": [
            {"path": "queue.py", "hunks": [{"lines": [{"op": "+", "new": 11, "text": "retry()"}]}]},
            {
                "path": "test_queue.py",
                "kind": "test",
                "hunks": [{"lines": [{"op": "+", "new": 7, "text": "assert retry()"}]}],
            },
        ],
    }
    scene: dict[str, object] = {
        "type": "groups",
        "groups": [{"id": "q", "title": "Queue", "sub": "Retries"}],
        "cite": [
            {"line": "queue.py:11", "match": "retry"},
            {"line": "test_queue.py:7", "match": "retry"},
        ],
    }
    board = {"scenes": [scene]}
    stops = review(board, source)
    for invalid in (None, "Verify queue.py", "Verify queue.py?", "retry?"):
        scene["review_question"] = invalid
        with pytest.raises(ValueError, match="review_question"):
            review_graphic.brief(source, board, stops)
    scene["review_question"] = "Do failed jobs retry?"
    info = review_graphic.brief(source, board, stops)
    assert [line.text for line in info.lines if line.role == "panel"] == ["Do failed jobs retry?"]
    assert [line.text for line in info.lines if line.role == "row"] == [
        "queue.py:11  with  test_queue.py:7"
    ]
