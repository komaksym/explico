"""System View groups keep arrow labels clear of cards and text in every look."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from xplico.explainer.check import verify_board
from xplico.explainer.render import render
from xplico.explainer.voice import NoneBackend

LINES = [
    "values = [1,,3]",
    "empty_value = 0",
    "return [1, 0, 3]",
    "return (1, 0, 3)",
    "qsa_paged_mqa_logits = score()",
    "cudaGridDependency()",
    "dtype: torch.dtype = dtype",
    "tests_pin = empty_value",
    "Custom host = spread update",
    "should_isolate = true",
    "Clear active state",
    "Restore effect = finally",
    "changed_line = 1",
]


def _sample() -> tuple[dict[str, Any], dict[str, Any]]:
    path = "src/shop.py"
    m: dict[str, Any] = {
        "pr": "acme/shop#12",
        "title": "Empty values become zero",
        "author": "ann",
        "base_sha": "1" * 40,
        "head_sha": "2" * 40,
        "files": [
            {
                "path": path,
                "kind": "code",
                "status": "modified",
                "added": len(LINES),
                "removed": 0,
                "hunks": [
                    {
                        "old_start": 1,
                        "new_start": 1,
                        "lines": [
                            {"op": "+", "new": i + 1, "old": None, "text": text}
                            for i, text in enumerate(LINES)
                        ],
                    }
                ],
            },
            {
                "path": "tests/test_shop.py",
                "kind": "test",
                "status": "modified",
                "added": 1,
                "removed": 0,
                "hunks": [
                    {
                        "old_start": 1,
                        "new_start": 1,
                        "lines": [
                            {"op": "+", "new": 1, "old": None, "text": "def test_empty_value():"}
                        ],
                    }
                ],
            },
        ],
        "symbols": [],
        "edges": [],
        "tour": [],
        "brief": {
            "files": [
                {"path": path, "kind": "code", "added": len(LINES), "removed": 0},
                {"path": "tests/test_shop.py", "kind": "test", "added": 1, "removed": 0},
            ],
            "checks": [],
            "look_first": [],
            "mismatches": [],
        },
    }
    sparse = {
        "type": "groups",
        "groups": [
            {
                "id": "input",
                "col": 0,
                "row": True,
                "title": "Request",
                "sub": "Ids with an empty slot",
                "tone": "context",
                "items": [{"id": "req", "text": "1,,3", "line": f"{path}:1"}],
            },
            {
                "id": "field",
                "col": 1,
                "row": True,
                "title": "Field",
                "sub": "Maps empty to empty_value",
                "tone": "change",
                "items": [{"id": "ev", "text": "empty_value", "line": f"{path}:2"}],
            },
            {
                "id": "out",
                "col": 2,
                "row": True,
                "title": "Result",
                "sub": "ZeroList returns zero",
                "tone": "proof",
                "items": [
                    {"id": "list", "text": "[1, 0, 3]", "line": f"{path}:3"},
                    {"id": "tuple", "text": "(1, 0, 3)", "line": f"{path}:4"},
                ],
            },
        ],
        "cite": [
            {"line": f"{path}:1", "match": "values = [1,,3]"},
            {"line": f"{path}:2", "match": "empty_value = 0"},
            {"line": f"{path}:3", "match": "return [1, 0, 3]"},
            {"line": f"{path}:4", "match": "return (1, 0, 3)"},
        ],
        "say": ["An empty item becomes zero."],
        "cues": [
            {"at": [0, 0.15], "do": "show", "ids": ["req", "ev", "list", "tuple"]},
            {
                "at": [0, 0.45],
                "do": "arrow",
                "from": "input",
                "to": "field",
                "label": "1,,3",
                "tone": "change",
            },
            {
                "at": [0, 0.55],
                "do": "arrow",
                "from": "field",
                "to": "out",
                "label": "empty_value",
                "tone": "proof",
            },
        ],
    }
    dense = {
        "type": "groups",
        "groups": [
            {
                "id": "g_amd",
                "col": 0,
                "title": "AMD QSA",
                "sub": "FlyDSL prefill scoring",
                "tone": "part",
                "items": [
                    {
                        "id": "d1",
                        "text": "qsa_paged_mqa_logits",
                        "tone": "change",
                        "line": f"{path}:5",
                    },
                    {"id": "d2", "text": "cudaGridDependency", "tone": "part", "line": f"{path}:6"},
                ],
            },
            {
                "id": "g_gdn",
                "col": 1,
                "title": "GDN decode",
                "sub": "PDL, prefetch, and split-V",
                "tone": "change",
                "items": [
                    {
                        "id": "k1",
                        "text": "cudaGridDependency",
                        "tone": "change",
                        "line": f"{path}:6",
                    }
                ],
            },
            {
                "id": "g_mamba",
                "col": 2,
                "title": "Mamba plumbing",
                "sub": "Conv, checkpoint, and gather",
                "tone": "part",
                "items": [
                    {"id": "p1", "text": "dtype: torch.dtype", "tone": "part", "line": f"{path}:7"}
                ],
            },
        ],
        "cite": [
            {"line": f"{path}:5", "match": "qsa_paged_mqa_logits = score()"},
            {"line": f"{path}:6", "match": "cudaGridDependency()"},
            {"line": f"{path}:7", "match": "dtype: torch.dtype = dtype"},
        ],
        "say": ["Kernels cover decode and Mamba state."],
        "cues": [
            {
                "at": [0, 0.45],
                "do": "arrow",
                "from": "g_amd",
                "to": "g_gdn",
                "label": "kernel coverage",
            },
            {
                "at": [0, 0.55],
                "do": "arrow",
                "from": "g_gdn",
                "to": "g_mamba",
                "label": "state plumbing",
            },
        ],
    }
    svelte = {
        "type": "groups",
        "groups": [
            {
                "id": "after-spread",
                "title": "Spread update",
                "sub": "Custom hosts set attributes",
                "tone": "context",
                "col": 0,
                "items": [{"id": "host", "text": "Custom host", "line": f"{path}:9"}],
            },
            {
                "id": "after-clear",
                "title": "Isolate setters",
                "sub": "Clear active reaction and effect",
                "tone": "change",
                "col": 1,
                "items": [
                    {"id": "isolate", "text": "should_isolate", "line": f"{path}:10"},
                    {"id": "clear", "text": "Clear active state", "line": f"{path}:11"},
                ],
            },
            {
                "id": "after-restore",
                "title": "Restore context",
                "sub": "Finally block returns old state",
                "tone": "proof",
                "col": 2,
                "items": [{"id": "restore", "text": "Restore effect", "line": f"{path}:12"}],
            },
        ],
        "cite": [
            {"line": f"{path}:9", "match": "Custom host = spread update"},
            {"line": f"{path}:10", "match": "should_isolate = true"},
            {"line": f"{path}:11", "match": "Clear active state"},
            {"line": f"{path}:12", "match": "Restore effect = finally"},
        ],
        "say": ["Spread updates isolate setters and restore the old context."],
        "cues": [
            {
                "at": [0, 0.35],
                "do": "arrow",
                "from": "after-spread",
                "to": "after-clear",
                "label": "Custom host",
                "tone": "change",
            },
            {
                "at": [0, 0.55],
                "do": "arrow",
                "from": "after-clear",
                "to": "after-restore",
                "label": "Restore in finally",
                "tone": "proof",
            },
        ],
    }
    listing = {
        "type": "list",
        "heading": "What the new tests pin",
        "items": [{"id": "t1", "text": "empty_value", "cite": f"{path}:8"}],
        "cite": [{"line": f"{path}:8", "match": "tests_pin = empty_value"}],
        "say": ["The tests pin empty values."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    listing_big = {
        "type": "list",
        "heading": "Ignored heading",
        "big": "{tests_added}",
        "label": "changed lines",
        "items": [{"id": "t2", "text": "changed_line", "cite": f"{path}:13"}],
        "cite": [{"line": f"{path}:13", "match": "changed_line = 1"}],
        "say": ["The change adds lines."],
        "cues": [{"at": [0, 0.2], "do": "items", "step": 0.2}],
    }
    board = {
        "title": "Empty values become zero",
        "review_question": "Does an empty item become zero?",
        "scenes": [
            {
                "type": "title",
                "kicker": "acme/shop #12",
                "title": "Empty values become zero",
                "say": ["Empty values become zero."],
                "cues": [],
            },
            sparse,
            dense,
            svelte,
            listing,
            listing_big,
        ],
    }
    return m, board


OVERLAP_JS = """() => {
  const opacity = el => {
    let value = 1;
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
      value *= parseFloat(cs.opacity) || 0;
    }
    return value;
  };
  const rect = el => {
    const r = el.getBoundingClientRect();
    return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height};
  };
  const hit = (a, b) => {
    const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return ox > 1 && oy > 1;
  };
  const labels = [...document.querySelectorAll('.galabel')].filter(e => opacity(e) > 0.05).map(e => ({el: e, r: rect(e), text: e.textContent}));
  const cards = [...document.querySelectorAll('.grp, .pill:not(.fly)')].filter(e => opacity(e) > 0.05).map(e => ({r: rect(e), cls: e.className, text: e.textContent.trim().slice(0, 40)}));
  const texts = [...document.querySelectorAll('.grp .gt, .grp .gs, .pill .pt')].filter(e => opacity(e) > 0.05).map(e => ({r: rect(e), text: e.textContent.trim().slice(0, 40)}));
  const hits = [];
  const out = [];
  for (let i = 0; i < labels.length; i++) {
    const a = labels[i];
    if (a.r.left < 29 || a.r.right > 1920 - 29 || a.r.top < 95 || a.r.bottom > 863) {
      out.push({label: a.text, box: a.r});
    }
    for (const c of cards) if (hit(a.r, c.r)) hits.push({label: a.text, card: c.text});
    for (const c of texts) if (hit(a.r, c.r)) hits.push({label: a.text, text: c.text});
    for (let j = i + 1; j < labels.length; j++) if (hit(a.r, labels[j].r)) hits.push({label: a.text, otherLabel: labels[j].text});
  }
  const groups = [...document.querySelectorAll('.grp')].filter(e => opacity(e) > 0.05).map(e => ({...rect(e), left: parseFloat(e.style.left), right: parseFloat(e.style.left) + parseFloat(e.style.width)}));
  const pills = [...document.querySelectorAll('.pill:not(.fly)')].filter(e => opacity(e) > 0.05).map(e => rect(e));
  return {
    labels: labels.map(l => ({text: l.text, ...l.r})),
    hits, outside: out, groups, pills,
    key: Object.fromEntries(window.XPLICO_KEY.map(([k, v]) => [k.toLowerCase(), v])),
  };
}"""


def _scene_times(page: Any, index: int) -> list[float]:
    scene = page.evaluate("i => window.BOARD.scenes[i]", index)
    start, end = float(scene["start"]), float(scene["end"])
    times = {start + 0.05, start + 0.2, start + 0.35}
    for cue in scene.get("cues", []):
        if isinstance(cue.get("t"), (int, float)):
            t = float(cue["t"])
            times.update({t, t + 0.15, t + 0.32, t + 0.55, t + 0.8})
    times.add((start + end) / 2)
    times.add(end - 0.45)
    return sorted(t for t in times if start <= t <= end)


@pytest.mark.parametrize("look", ["stripe-editorial", "dark", "sorting"])
def test_arrow_labels_clear_cards_text_and_each_other_in_every_look(
    tmp_path: Path, look: str
) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    m, board = _sample()
    facts = verify_board(board, m)
    out = tmp_path / look
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, look_name=look)

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true", timeout=20000)
        page.evaluate("() => document.fonts.ready")
        assert errors == []

        key = None
        for index in (1, 2, 3):
            times = _scene_times(page, index)
            for t in times:
                page.evaluate("t => seek(t)", t)
                state = page.evaluate(OVERLAP_JS)
                key = state["key"]
                assert state["hits"] == [], (look, index, t, state["hits"])
                assert state["outside"] == [], (look, index, t, state["outside"])
        assert key is not None

        # Sparse webargs-like scene: centered, with real room on both sides of each label.
        page.evaluate("t => seek(t)", page.evaluate("() => window.BOARD.scenes[1].end - 0.45"))
        sparse = page.evaluate(OVERLAP_JS)
        assert sparse["groups"], look
        center = (
            min(g["left"] for g in sparse["groups"]) + max(g["right"] for g in sparse["groups"])
        ) / 2
        assert center == pytest.approx(960, abs=3), (look, center)
        assert len(sparse["labels"]) == 2
        groups = sorted(sparse["groups"], key=lambda g: g["left"])
        first_label, second_label = sorted(sparse["labels"], key=lambda item: item["left"])
        assert first_label["left"] - groups[0]["right"] >= 8, (look, first_label, groups[0])
        assert groups[1]["left"] - first_label["right"] >= 8, (look, first_label, groups[1])
        assert second_label["left"] - groups[1]["right"] >= 8, (look, second_label, groups[1])
        assert groups[2]["left"] - second_label["right"] >= 8, (look, second_label, groups[2])

        # Semantic tones color groups/pills and arrow labels from the shared key.
        colors = page.evaluate("""() => {
          const style = id => getComputedStyle(document.querySelector(`#scale .pill[data-id="${id}"]`));
          const lab = text => [...document.querySelectorAll('.galabel')]
            .find(e => e.textContent === text);
          return {
            req: style('req').borderColor,
            ev: style('ev').borderColor,
            list: style('list').borderColor,
            tuple: style('tuple').borderColor,
            l1: getComputedStyle(lab('1,,3')).color,
            l2: getComputedStyle(lab('empty_value')).color,
            fieldGroup: getComputedStyle(document.querySelector('.grp[data-id="field"]')).borderColor,
          };
        }""")

        def rgb(hex_: str) -> str:
            return "rgb({}, {}, {})".format(*(int(hex_[i : i + 2], 16) for i in (1, 3, 5)))

        assert colors["req"] == rgb(key["context"])
        assert colors["ev"] == rgb(key["change"])
        assert colors["list"] == colors["tuple"] == rgb(key["proof"])
        assert colors["l1"] == rgb(key["change"])
        assert colors["l2"] == rgb(key["proof"])
        assert len({colors["req"], colors["ev"], colors["list"]}) == 3, (look, colors)
        if look != "sorting":
            channels = [
                int(c)
                for c in colors["fieldGroup"]
                .replace("rgba(", "")
                .replace("rgb(", "")
                .split(",")[:3]
            ]
            assert channels == [
                int(c) for c in rgb(key["change"]).replace("rgb(", "").replace(")", "").split(", ")
            ], (look, colors)

        # A documented heading-only list scene shows its heading, never "undefined";
        # legacy big/label still takes precedence when both are present.
        page.evaluate("t => seek(t)", page.evaluate("() => window.BOARD.scenes[4].end - 0.45"))
        list_text = page.locator(".scene").nth(4).inner_text()
        assert "What the new tests pin" in list_text
        assert "undefined" not in list_text
        page.evaluate("t => seek(t)", page.evaluate("() => window.BOARD.scenes[5].end - 0.45"))
        big_text = page.locator(".scene").nth(5).inner_text()
        assert "changed lines" in big_text
        assert "Ignored heading" not in big_text
        assert "undefined" not in big_text
        assert page.locator(".scene").nth(5).locator(".list .big").inner_text() == "1"
        browser.close()


def test_svelte_custom_host_and_restore_labels_clear_long_subtitles(tmp_path: Path) -> None:
    playwright = pytest.importorskip("playwright.sync_api")
    m, board = _sample()
    facts = verify_board(board, m)
    out = tmp_path / "svelte-real"
    render(board, m, facts, out, NoneBackend(), None, keys_only=True, look_name="stripe-editorial")
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto((out / "player.html").as_uri())
        page.wait_for_function("window.ready === true", timeout=20000)
        page.evaluate("() => document.fonts.ready")
        page.evaluate("t => seek(t)", page.evaluate("() => window.BOARD.scenes[3].end - 0.45"))
        state = page.evaluate(OVERLAP_JS)
        assert [label["text"] for label in state["labels"]] == ["Custom host", "Restore in finally"]
        assert state["hits"] == []
        assert state["outside"] == []
        browser.close()
