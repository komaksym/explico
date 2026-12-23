from __future__ import annotations

import json
import struct
import subprocess
import tempfile
import types
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from xplico import facts
from xplico.presentation import card, diagram
from xplico.presentation import infographic as gate
from xplico.presentation.comment import render_comment

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data" / "infographic"

NOISE: list[tuple[str, float]] = [
    ("ittubonty", 4),
    ("seesteen", 0),
    ("teamtne", 0),
    ("borate", 9),
    ("fae", 0),
    ("present", 24),
    ("second", 28),
    ("x", 68),
]


def sample_map() -> dict[str, Any]:
    return {
        "pr": "o/r#1",
        "url": None,
        "title": "Fix cart totals",
        "author": "ann",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "brief": {
            "pr": "o/r#1",
            "title": "Fix cart totals",
            "head_sha": "b" * 40,
            "files": [
                {
                    "path": "cart.py",
                    "kind": "code",
                    "added": 3,
                    "removed": 1,
                    "named": True,
                    "sensitive": "external calls",
                },
                {
                    "path": "tests/test_cart.py",
                    "kind": "test",
                    "added": 2,
                    "removed": 0,
                    "named": True,
                },
            ],
            "checks": [{"name": "unit", "state": "passed"}],
            "mismatches": [],
            "look_first": [{"path": "cart.py"}],
        },
        "files": [
            {
                "path": "cart.py",
                "kind": "code",
                "status": "modified",
                "language": "python",
                "sensitive": "external calls",
                "added": 3,
                "removed": 1,
                "hunks": [],
                "symbols": ["cart.py::apply_discount"],
            },
            {
                "path": "tests/test_cart.py",
                "kind": "test",
                "status": "added",
                "language": "python",
                "sensitive": None,
                "added": 2,
                "removed": 0,
                "hunks": [],
                "symbols": ["tests/test_cart.py::test_total"],
            },
        ],
        "symbols": [
            {
                "id": "cart.py::apply_discount",
                "path": "cart.py",
                "qualname": "apply_discount",
                "kind": "function",
                "status": "modified",
                "span": [10, 20],
                "base_span": [10, 18],
                "added": 3,
                "removed": 1,
                "hunks": [],
                "call_sites": 2,
            },
            {
                "id": "tests/test_cart.py::test_total",
                "path": "tests/test_cart.py",
                "qualname": "test_total",
                "kind": "function",
                "status": "added",
                "span": [1, 9],
                "base_span": None,
                "added": 2,
                "removed": 0,
                "hunks": [],
                "call_sites": 0,
            },
        ],
        "edges": [
            {
                "source": "tests/test_cart.py::test_total",
                "target": "cart.py::apply_discount",
                "status": "kept",
                "resolution": "exact",
            }
        ],
        "tour": [],
    }


def tsv(words: list[tuple[str, float]]) -> str:
    """One text line of words laid out left to right, 40 px wide with 10 px gaps."""
    head = ["level", "page", "block", "par", "line", "word", "l", "t", "w", "h", "conf", "text"]
    rows = [chr(9).join(head)]
    for i, (word, conf) in enumerate(words):
        rows.append(
            chr(9).join(
                ["5", "1", "1", "1", "1", str(i + 1), str(i * 50), "0", "40", "20", str(conf), word]
            )
        )
    return chr(10).join(rows)


def tiny_brief() -> gate.InfographicBrief:
    return gate.InfographicBrief(
        "Cart totals",
        (
            gate.BriefLine("headline", "Cart totals"),
            gate.BriefLine("chip", "2 files"),
            gate.BriefLine("note", gate.DISCLOSURE),
        ),
    )


def read(text: str, mode: str, conf: float = 90.0) -> gate.OcrRead:
    return gate.OcrRead(mode, gate.parse_tsv(tsv([(w, conf) for w in text.split()])))


def test_infobrief_words_are_checked() -> None:
    m = sample_map()
    brief = gate.infobrief(m, m["brief"], None)
    found = facts.compute_facts(m, m["brief"])
    look = card.look_first(m, m["brief"], 3, None)
    assert brief.title == card.headline(m, None)
    assert brief.title == "Fix cart totals"
    expected: list[tuple[str, str]] = [("headline", "Fix cart totals")]
    expected.append(("label", gate.LOOK_LABEL))
    expected += [("row", f"{e.name} in {e.path}") for e in look]
    assert [e.name for e in look] == ["apply_discount"]
    expected.append(("verdict", found.test_verdict))
    expected.append(("note", gate.DISCLOSURE))
    assert [(line.role, line.text) for line in brief.lines] == expected
    assert all(role != "chip" for role, _text in [(line.role, line.text) for line in brief.lines])
    assert all(
        text != gate.RISKY_LABEL for _role, text in [(line.role, line.text) for line in brief.lines]
    )
    assert gate.LOOK_LABEL in render_comment(m, m["brief"], None)
    assert gate.RISKY_LABEL in render_comment(m, m["brief"], None)
    assert "cart" in gate.allowed_words(brief)


def test_infobrief_deterministic(tmp_path: Path) -> None:
    m = sample_map()
    first = gate.write_brief_json(gate.infobrief(m, m["brief"], None), tmp_path / "a.json")
    second = gate.write_brief_json(gate.infobrief(m, m["brief"], None), tmp_path / "b.json")
    assert first.read_bytes() == second.read_bytes()
    payload = json.loads(first.read_text())
    assert list(payload) == sorted(payload)


def test_brief_prompt_allows_icons_and_diagram_layouts() -> None:
    rules = gate.brief_dict(case_brief("librarysync-98"))["prompt_rules"]
    assert "Icons are allowed beside text but contain no letters or digits." in rules
    assert any("arrow" in rule for rule in rules)
    assert not any("Use no icons" in rule or "one text column" in rule for rule in rules)


def test_infobrief_caps_drop_risky_then_look() -> None:
    m = sample_map()
    m["brief"]["files"] = [
        {"path": f"s{i}.py", "kind": "code", "sensitive": "external calls"} for i in range(30)
    ]
    brief = gate.infobrief(m, m["brief"], None)
    total = sum(len(gate.tokenize(line.text)) for line in brief.lines)
    assert total <= gate.MAX_WORDS
    assert any(line.role == "headline" for line in brief.lines)
    assert any(line.role == "note" for line in brief.lines)
    for line in brief.lines:
        assert len(line.text) <= gate.LINE_LIMIT


def test_gate_exact_text_passes() -> None:
    brief = tiny_brief()
    reads = (
        read("Cart totals 2 files Infographic drawn by AI Words from xplico", "psm-3"),
        read("Cart totals 2 files Infographic drawn by AI Words from xplico", "psm-11"),
    )
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_missing_word_fails() -> None:
    brief = tiny_brief()
    reads = (
        read("Cart 2 files Infographic drawn by AI Words from xplico", "psm-3"),
        read("Cart 2 files Infographic drawn by AI Words from xplico", "psm-11"),
    )
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "missing"
    assert any("totals" in toks for _, toks in decision.missing)


def test_gate_invented_word_fails() -> None:
    brief = tiny_brief()
    reads = (
        read(
            "Cart totals 2 files watermelon Infographic drawn by AI Words from xplico",
            "psm-3",
            90.0,
        ),
        read("Cart totals 2 files Infographic drawn by AI Words from xplico", "psm-11"),
    )
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "invented"
    assert [tok for tok, _ in decision.invented] == ["watermelon"]


def test_gate_wrong_number_fails() -> None:
    brief = tiny_brief()
    reads = (
        read("Cart totals 7 files Infographic drawn by AI Words from xplico", "psm-3"),
        read("Cart totals 7 files Infographic drawn by AI Words from xplico", "psm-11"),
    )
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "invented"
    assert "7" in [tok for tok, _ in decision.invented]


def test_standalone_zero_cannot_be_replaced_by_the_letter_o() -> None:
    brief = gate.InfographicBrief("Range", (gate.BriefLine("headline", "Range -0"),))
    for text, expected in (("Range -0", "pass"), ("Range -O", "invented")):
        reads = tuple(read(text, mode) for mode in ("psm-3", "psm-11"))
        assert gate.score_ocr(reads, brief).verdict == expected


def test_gate_negation_fails() -> None:
    brief = tiny_brief()
    reads = (
        read("Cart totals 2 files not Infographic drawn by AI Words from xplico", "psm-3", 90.0),
        read("Cart totals 2 files Infographic drawn by AI Words from xplico", "psm-11"),
    )
    assert gate.score_ocr(reads, brief).verdict == "invented"


def test_gate_low_confidence_noise_passes() -> None:
    brief = tiny_brief()
    words = [
        (w, c)
        for w, c in [("Cart", 90.0), ("totals", 90.0), ("2", 88.0), ("files", 90.0)]
        + [
            ("Infographic", 90.0),
            ("drawn", 90.0),
            ("by", 90.0),
            ("AI", 90.0),
            ("Words", 90.0),
            ("from", 90.0),
            ("xplico", 90.0),
        ]
    ]
    words += NOISE
    reads = (
        gate.OcrRead("psm-3", gate.parse_tsv(tsv(words))),
        gate.OcrRead("psm-11", gate.parse_tsv(tsv(words))),
    )
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "pass", decision


def test_gate_low_confidence_counts_for_coverage() -> None:
    brief = tiny_brief()
    reads = (
        gate.OcrRead(
            "psm-3",
            gate.parse_tsv(
                tsv(
                    [
                        ("Cart", 90.0),
                        ("totals", 90.0),
                        ("2", 88.0),
                        ("files", 20.0),
                        ("Infographic", 90.0),
                        ("drawn", 90.0),
                        ("by", 90.0),
                        ("AI", 90.0),
                        ("Words", 90.0),
                        ("from", 90.0),
                        ("xplico", 90.0),
                    ]
                )
            ),
        ),
        gate.OcrRead(
            "psm-11", gate.parse_tsv(tsv([("Cart", 90.0), ("totals", 90.0), ("2", 88.0)]))
        ),
    )
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_split_word_passes() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", "checkout counter"),))
    reads = (
        read("check out counter", "psm-3"),
        read("check out counter", "psm-11"),
    )
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_merged_neighbors_pass() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", "PR A then PR B"),))
    reads = (read("PRA then PRB", "psm-3"), read("PRA then PRB", "psm-11"))
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_merge_of_words_out_of_order_fails() -> None:
    text = "Cart totals 2 files Infographic drawn by AI Words from xplico"
    reads = (read(text + " totalscart", "psm-3"), read(text, "psm-11"))
    decision = gate.score_ocr(reads, tiny_brief())
    assert decision.verdict == "invented"
    assert [tok for tok, _ in decision.invented] == ["totalscart"]


def test_gate_lost_short_word_is_missing_even_beside_a_long_one() -> None:
    text = "Cart totals 2 files Infographic drawn by Words from xplico"
    decision = gate.score_ocr((read(text, "psm-3"), read(text, "psm-11")), tiny_brief())
    assert decision.verdict == "missing"
    assert decision.missing == ((gate.DISCLOSURE, ("ai",)),)


def test_gate_reads_capital_i_as_lowercase_l() -> None:
    brief = gate.InfographicBrief(
        "t", (gate.BriefLine("chip", "CI 4/4 passed"), gate.BriefLine("note", gate.DISCLOSURE))
    )
    text = "Cl 4/4 passed Infographic drawn by Al. Words from xplico."
    assert gate.score_ocr((read(text, "psm-3"), read(text, "psm-11")), brief).verdict == "pass"


def test_gate_code_name_must_be_spelled_exactly() -> None:
    brief = gate.InfographicBrief(
        "t", (gate.BriefLine("row", "noteCommand.multicursor.onComplete in src/commands/note.ts"),)
    )
    drawn = "noteCommand.multicursor.onCComplete in src/commands/note.ts"
    decision = gate.score_ocr((read(drawn, "psm-3"), read(drawn, "psm-11")), brief)
    assert decision.verdict == "invented"
    assert [tok for tok, _ in decision.invented] == ["onccomplete"]


def test_gate_stable_prose_misspelling_is_rejected() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("verdict", "No direct test evidence"),))
    drawn = "No direct test evidcnce"
    decision = gate.score_ocr((read(drawn, "psm-3"), read(drawn, "psm-11")), brief)
    assert decision.verdict == "invented"


def blank_png(path: Path) -> Path:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + b"\x00" * 192 for _ in range(64))))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)
    return path


@pytest.mark.skipif(not gate.tesseract_version(), reason="Tesseract is unavailable")
def test_gate_unreadable(tmp_path: Path) -> None:
    decision = gate.gate(blank_png(tmp_path / "blank.png"), tiny_brief())
    assert decision.verdict == "unreadable"


def test_gate_without_tesseract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil as _shutil

    monkeypatch.setattr(_shutil, "which", lambda _name: None)
    png = blank_png(tmp_path / "blank.png")
    assert gate.gate(png, tiny_brief()).verdict == "tool"
    assert gate.tool_decision().verdict == "tool"


def session_brief(slug: str) -> gate.InfographicBrief:
    spec = json.loads((DATA / slug / "lines.json").read_text())
    title = str(spec["title"])
    lines = tuple(gate.BriefLine("row", str(text)) for text in spec["lines"])
    return gate.InfographicBrief(title, lines)


SESSION = (
    "comparator-split",
    "matched-pair-flow",
    "next-steps-roadmap",
    "pr-infographic-flow",
    "review-bias-2026-10-10",
)


def session_reads(slug: str) -> tuple[gate.OcrRead, ...]:
    return tuple(
        gate.OcrRead(name, gate.parse_tsv((DATA / slug / f"{name}.tsv").read_text()))
        for name in ("psm3", "psm11", "psm3-dpi150", "psm11-dpi150")
    )


REJECTED = {
    "comparator-split": (
        "missing",
        ("You", "Agents give the broad ranking. You judge the interactive tools."),
    ),
    "next-steps-roadmap": (
        "missing",
        (
            "1",
            "2",
            "3",
            "4",
            "3 practice PRs",
            "Seal",
            "Everything frozen",
            "Agents: 4 options, same PRs",
            "Change the product before the seal. After it, any change starts a new study.",
        ),
    ),
    "review-bias-2026-10-10": ("missing", ("Mixed result",)),
}


def test_gate_session_images_record_false_rejections() -> None:
    """Icon reads ("ak", "j", "se", "al") no longer reject; no read finds the lines still missing."""
    for slug in SESSION:
        decision = gate.score_ocr(session_reads(slug), session_brief(slug))
        found = (
            decision.verdict,
            tuple(tok for tok, _ in decision.invented)
            or tuple(text for text, _ in decision.missing),
        )
        assert found == REJECTED.get(slug, ("pass", ())), slug


@pytest.mark.parametrize("word", ["guaranteed", "37", "not"])
def test_gate_session_images_with_a_clear_extra_word_fail(word: str) -> None:
    for slug in SESSION:
        first, *rest = session_reads(slug)
        planted = gate.OcrRead(first.mode, (gate.OcrWord(word, 90.0), *first.words))
        decision = gate.score_ocr((planted, *rest), session_brief(slug))
        assert decision.verdict == "invented", slug
        assert word in [tok for tok, _ in decision.invented], slug


CANDIDATES = {
    "v2-librarysync-98-candidate-02": ("pass", ()),
    "v2-em-5756-candidate-01": ("pass", ()),
    "v2-swarm-116-candidate-01": ("invented", ("9",)),
    "v2-swarm-116-candidate-02": ("pass", ()),
    "librarysync-98-candidate-01": ("missing", ("Infographic drawn by AI. Words from xplico.",)),
    "librarysync-98-candidate-02": ("pass", ()),
    "librarysync-98-candidate-03": ("pass", ()),
    "em-5756-candidate-01": ("invented", ("onccomplete",)),
    "em-5756-candidate-02": ("pass", ()),
    "em-5756-candidate-03": ("pass", ()),
    "swarm-116-candidate-01": ("pass", ()),
}


@pytest.mark.parametrize("slug", sorted(CANDIDATES))
def test_gate_judges_drawn_candidates_by_what_they_show(slug: str) -> None:
    """Defect: icons read as "q", "j", "en", one read saw "42" for "12", and column layouts broke
    page order, so correct diagrams failed. Two candidates really misspell: "pnc" and
    "onCComplete"."""
    decision = gate.score_ocr(
        session_reads(f"candidates/{slug}"), session_brief(f"candidates/{slug}")
    )
    found = (
        decision.verdict,
        tuple(tok for tok, _ in decision.invented) or tuple(text for text, _ in decision.missing),
    )
    assert found == CANDIDATES[slug]


@pytest.mark.parametrize("word", ["if", "37", "not", "guaranteed"])
@pytest.mark.parametrize("slug", [s for s, (v, _) in sorted(CANDIDATES.items()) if v == "pass"])
def test_gate_word_every_read_sees_in_one_place_fails(slug: str, word: str) -> None:
    path = f"candidates/{slug}"
    reads = tuple(
        gate.OcrRead(r.mode, (*r.words, gate.OcrWord(word, 90.0, (1500, 2, 80, 30))))
        for r in session_reads(path)
    )
    decision = gate.score_ocr(reads, session_brief(path))
    assert decision.verdict == "invented"
    assert word in dict(decision.invented)


def test_gate_lone_letter_is_an_icon_but_a_letter_in_text_is_not() -> None:
    path = "candidates/librarysync-98-candidate-02"
    lone = gate.OcrWord("Y", 90.0, (1500, 2, 30, 30))
    beside = gate.OcrWord("Y", 90.0, (1500, 2, 30, 30))
    text = gate.OcrWord("today", 90.0, (1540, 2, 90, 30))
    alone = tuple(gate.OcrRead(r.mode, (*r.words, lone)) for r in session_reads(path))
    inline = tuple(gate.OcrRead(r.mode, (*r.words, beside, text)) for r in session_reads(path))
    assert "y" in dict(gate.score_ocr(alone, session_brief(path)).invented)
    assert "y" in dict(gate.score_ocr(inline, session_brief(path)).invented)


def wordy(n: int) -> str:
    return " ".join(f"word{i}" for i in range(n))


def test_fit_words_drops_risky_first_and_never_orphans_a_label() -> None:
    head = [gate.BriefLine("headline", wordy(9))]
    head += [gate.BriefLine("chip", wordy(5)) for _ in range(6)]
    look_label = gate.BriefLine("label", gate.LOOK_LABEL)
    risky_label = gate.BriefLine("label", gate.RISKY_LABEL)
    verdict = gate.BriefLine("verdict", wordy(10))
    note = gate.BriefLine("note", wordy(6))

    lines = tuple(
        head
        + [look_label, gate.BriefLine("row", wordy(4))]
        + [risky_label]
        + [gate.BriefLine("row", "risk one two three"), gate.BriefLine("row", wordy(25))]
        + [verdict, note]
    )
    kept = gate._fit_words(lines)
    texts = [line.text for line in kept]
    assert texts.count(risky_label.text) == 1
    assert wordy(25) not in texts
    assert "risk one two three" in texts
    assert wordy(4) in texts

    single = tuple(
        head
        + [look_label, gate.BriefLine("row", wordy(12))]
        + [risky_label]
        + [gate.BriefLine("row", wordy(12))]
        + [verdict, note]
    )
    kept = gate._fit_words(single)
    roles = [(line.role, line.text) for line in kept]
    assert ("label", gate.RISKY_LABEL) not in roles
    assert ("label", gate.LOOK_LABEL) in roles
    assert sum(len(gate.tokenize(line.text)) for line in kept) <= gate.MAX_WORDS

    norisky = tuple(
        head
        + [look_label, gate.BriefLine("row", wordy(4)), gate.BriefLine("row", wordy(25))]
        + [verdict, note]
    )
    kept = gate._fit_words(norisky)
    rows = [line.text for line in kept if line.role == "row"]
    assert rows == [wordy(4)]


def test_em5756_brief_keeps_look_rows_without_orphan_labels() -> None:
    case = ROOT / "tests" / "data" / "trustworthiness" / "em-5756"
    m = json.loads((case / "map.json").read_text())
    board = json.loads((case / "board.json").read_text())
    brief = gate.infobrief(m, m.get("brief"), board)
    assert sum(len(gate.tokenize(line.text)) for line in brief.lines) <= gate.MAX_WORDS
    rows = [line.text for line in brief.lines if line.role == "row"]
    assert rows == [
        "noteCommand.multicursor.onComplete in src/commands/note.ts",
        "openCommandCenterCommand.exec in src/commands/openCommandCenter.ts",
        "CommandCenter in src/components/CommandCenter/CommandCenter.tsx",
    ]
    labels = [line.text for line in brief.lines if line.role == "label"]
    assert labels == [gate.LOOK_LABEL]
    for i, line in enumerate(brief.lines):
        if line.role == "label":
            following = [later.role for later in brief.lines[i + 1 :]]
            assert following and following[0] == "row", line.text


def test_brief_over_max_words_keeps_no_label_without_a_row() -> None:
    head = [gate.BriefLine("headline", wordy(9))]
    head += [gate.BriefLine("chip", wordy(5)) for _ in range(6)]
    lines = tuple(
        head
        + [gate.BriefLine("label", gate.LOOK_LABEL), gate.BriefLine("row", wordy(12))]
        + [gate.BriefLine("label", gate.RISKY_LABEL), gate.BriefLine("row", wordy(12))]
        + [gate.BriefLine("verdict", wordy(10)), gate.BriefLine("note", wordy(6))]
    )
    assert sum(len(gate.tokenize(line.text)) for line in lines) > gate.MAX_WORDS
    kept = gate._fit_words(lines)
    for i, line in enumerate(kept):
        if line.role == "label":
            assert i + 1 < len(kept) and kept[i + 1].role == "row", line.text
    assert ("label", gate.RISKY_LABEL) not in [(line.role, line.text) for line in kept]


@pytest.mark.parametrize("word", ["no", "if", "or", "we", "as", "the", "q", "zx"])
def test_gate_foreign_short_words_and_stopwords_fail(word: str) -> None:
    text = "Cart totals 2 files Infographic drawn by AI Words from xplico"
    decision = gate.score_ocr((read(text + " " + word, "psm-3"),), tiny_brief())
    assert decision.verdict == "invented"
    assert word in dict(decision.invented)


@pytest.mark.parametrize("drawn", ["kiii in src/kiii.py", "k ill in src/kill.py"])
def test_gate_code_tokens_cannot_fold_or_split(drawn: str) -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", "kill in src/kill.py"),))
    decision = gate.score_ocr((read(drawn, "psm-3"),), brief)
    assert decision.verdict != "pass"
    assert decision.missing


def boxed_reads(words: tuple[gate.OcrWord, ...], count: int = 4) -> tuple[gate.OcrRead, ...]:
    return tuple(gate.OcrRead(str(i), words) for i in range(count))


def test_gate_accepts_whole_unspaced_path_and_line_number() -> None:
    brief = gate.InfographicBrief(
        "t",
        (
            gate.BriefLine("row", ".github/workflows/ci.yml"),
            gate.BriefLine("row", "cart.py:14 with test_cart.py:9"),
        ),
    )
    words = (
        gate.OcrWord(".github/workflows/ci.yml", 95.0, (0, 0, 500, 40)),
        gate.OcrWord("cart.py:14", 95.0, (0, 80, 180, 40)),
        gate.OcrWord("with", 95.0, (205, 80, 80, 40)),
        gate.OcrWord("test_cart.py:9", 95.0, (310, 80, 260, 40)),
    )
    decision = gate.score_ocr(boxed_reads(words), brief)
    assert decision.verdict == "pass"
    assert not decision.missing
    assert not decision.invented


def test_gate_rejects_confident_split_path_fragments_even_when_tight() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", ".github/workflows/ci.yml"),))
    words = (
        gate.OcrWord(".github/workf", gate.CONF_FLOOR, (0, 0, 230, 40)),
        gate.OcrWord("lows/ci.yml", gate.CONF_FLOOR, (245, 0, 250, 40)),
    )
    decision = gate.score_ocr(boxed_reads(words), brief)
    assert decision.verdict == "invented"
    assert {"workf", "lows"} <= set(dict(decision.invented))
    assert ".github/workflows/ci.yml" in dict(decision.missing)


def test_gate_accepts_unspaced_path_from_low_confidence_whole_and_split_reads() -> None:
    brief = gate.InfographicBrief(
        "t",
        (
            gate.BriefLine("row", ".github/workflows/ci.yml"),
            gate.BriefLine("row", "cart.py:14"),
        ),
    )
    line = (gate.OcrWord("cart.py:14", 91.8, (0, 80, 180, 40)),)
    whole = (
        *line,
        gate.OcrWord(".github/workflows/ci.yml", 62.6, (0, 0, 500, 40)),
    )
    split = (
        *line,
        gate.OcrWord(".github/workf", 32.1, (0, 0, 230, 40)),
        gate.OcrWord("lows/ci.yml", 32.1, (245, 0, 250, 40)),
    )
    reads = (gate.OcrRead("psm-3", whole), *(gate.OcrRead(str(i), split) for i in range(3)))
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "pass"
    assert not decision.missing
    assert not decision.invented


def test_gate_rejects_low_confidence_split_path_without_a_whole_read() -> None:
    brief = gate.InfographicBrief(
        "t",
        (
            gate.BriefLine("row", ".github/workflows/ci.yml"),
            gate.BriefLine("row", "cart.py:14"),
        ),
    )
    split = (
        gate.OcrWord(".github/workf", gate.CONF_FLOOR - 1, (0, 0, 230, 40)),
        gate.OcrWord("lows/ci.yml", gate.CONF_FLOOR - 1, (245, 0, 250, 40)),
        gate.OcrWord("cart.py:14", 91.8, (0, 80, 180, 40)),
    )
    decision = gate.score_ocr(boxed_reads(split), brief)
    assert decision.verdict == "missing"
    assert ".github/workflows/ci.yml" in dict(decision.missing)


@pytest.mark.parametrize(
    ("first_box", "second_box"),
    [
        ((0, 0, 230, 40), (260, 0, 250, 40)),
        ((84, 79, 270, 45), (368, 79, 226, 45)),
        ((0, 0, 230, 29), (241, 0, 250, 29)),
    ],
    ids=["wide-gap", "arial-visible-space", "normal-word-space"],
)
def test_gate_rejects_visible_space_inside_a_path_word(
    first_box: gate.Box, second_box: gate.Box
) -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", ".github/workflows/ci.yml"),))
    words = (
        gate.OcrWord(".github/workf", 90.0, first_box),
        gate.OcrWord("lows/ci.yml", 90.0, second_box),
    )
    decision = gate.score_ocr(boxed_reads(words), brief)
    assert decision.verdict == "invented"
    assert {"workf", "lows"} <= set(dict(decision.invented))
    assert ".github/workflows/ci.yml" in dict(decision.missing)


def test_gate_rejects_reversed_path_fragments() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", ".github/workflows/ci.yml"),))
    words = (
        gate.OcrWord(".github/workf", 90.0, (1000, 0, 230, 40)),
        gate.OcrWord("lows/ci.yml", 90.0, (0, 0, 250, 40)),
    )
    decision = gate.score_ocr(boxed_reads(words), brief)
    assert decision.verdict == "invented"
    assert {"workf", "lows"} <= set(dict(decision.invented))
    assert ".github/workflows/ci.yml" in dict(decision.missing)


def test_gate_rejects_changed_line_number_in_path_evidence() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", "cart.py:14 with test_cart.py:9"),))
    reads = tuple(read("cart.py:15 with test_cart.py:9", str(i), 95) for i in range(4))
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "invented"
    assert "15" in dict(decision.invented)
    assert any("14" in toks for _, toks in decision.missing)
    split = (
        gate.OcrWord("cart.py:1", 95.0, (0, 0, 180, 40)),
        gate.OcrWord("5", 95.0, (185, 0, 24, 40)),
        gate.OcrWord("with", 95.0, (220, 0, 80, 40)),
        gate.OcrWord("test_cart.py:9", 95.0, (310, 0, 260, 40)),
    )
    decision = gate.score_ocr(boxed_reads(split), brief)
    assert decision.verdict == "invented"
    assert {"1", "5"} <= set(dict(decision.invented))
    assert any("14" in toks for _, toks in decision.missing)


def test_gate_reports_foreign_words_and_missing_lines_together() -> None:
    decision = gate.score_ocr(
        (read("Cart 2 files watermelon Infographic drawn by AI Words from xplico", "psm-3"),),
        tiny_brief(),
    )
    assert decision.verdict == "invented"
    assert "watermelon" in dict(decision.invented)
    assert ("Cart totals", ("totals",)) in decision.missing


def test_gate_requires_every_reading(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate, "tesseract_version", lambda: "tesseract 5")
    text = "Cart totals 2 files Infographic drawn by AI Words from xplico"
    words = read(text, "psm-3").words
    monkeypatch.setattr(
        gate, "_read_mode", lambda _png, psm, dpi: words if (psm, dpi) == ("3", "") else None
    )
    decision = gate.gate(blank_png(tmp_path / "partial.png"), tiny_brief())
    assert decision.verdict == "tool"
    assert len(decision.detail["failed_modes"]) == len(gate.READS) - 1
    assert len(decision.detail["modes"]) == 1


def test_read_modes_reports_modes_that_fail_to_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    png = tmp_path / "unreadable.png"
    png.write_bytes(b"unreadable image bytes")
    monkeypatch.setattr(gate, "_OCR_CACHE", {})
    monkeypatch.setattr(gate, "_TESSERACT_VERSION", None)
    monkeypatch.delenv("XPLICO_OCR_CACHE_DIR", raising=False)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: types.SimpleNamespace(returncode=1, stdout=""),
    )

    reads, failed = gate.read_modes(png)

    assert reads == ()
    assert failed == [gate._mode_name(psm, dpi) for psm, dpi in gate.READS]


def test_read_mode_invokes_tesseract_with_relative_filename_and_parent_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nested = tmp_path / "deep" / "nested" / "dir"
    nested.mkdir(parents=True)
    png = blank_png(nested / "infographic.png")
    seen: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> Any:
        seen["cmd"] = cmd
        seen["cwd"] = kwargs.get("cwd")
        return types.SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(gate.shutil, "which", lambda name: "/opt/tesseract/bin/tesseract")
    monkeypatch.setattr(subprocess, "run", fake_run)

    words = gate._read_mode(png, "3", "150")

    assert words == ()
    assert seen["cmd"][:3] == ["/opt/tesseract/bin/tesseract", "infographic.png", "stdout"]
    assert "/" not in seen["cmd"][1] and "\\" not in seen["cmd"][1]
    assert seen["cwd"] == png.resolve().parent


def test_read_mode_passes_absolute_tesseract_binary_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nested = tmp_path / "deep" / "nested"
    nested.mkdir(parents=True)
    png = blank_png(nested / "shot.png")
    relative = str(Path("relative-bin") / "tesseract")
    binary = str(Path(relative).resolve())
    seen: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> Any:
        seen["cmd"] = cmd
        return types.SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(
        gate.shutil, "which", lambda name: relative if name == "tesseract" else None
    )
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert gate._read_mode(png, "3", "") == ()
    assert seen["cmd"][0] == binary
    assert Path(seen["cmd"][0]).is_absolute()


def test_read_mode_prefixes_option_like_filename_with_dot_slash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    png = blank_png(tmp_path / "-weird.png")
    seen: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> Any:
        seen["cmd"] = cmd
        return types.SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(gate.shutil, "which", lambda name: "/usr/local/bin/tesseract")
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert gate._read_mode(png, "3", "") == ()
    assert seen["cmd"][0] == "/usr/local/bin/tesseract"
    assert seen["cmd"][1] == "./-weird.png"


def test_read_mode_returns_none_when_tesseract_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    png = blank_png(tmp_path / "shot.png")
    monkeypatch.setattr(gate.shutil, "which", lambda name: None)

    def fail_run(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("subprocess.run must not run when tesseract is missing")

    monkeypatch.setattr(subprocess, "run", fail_run)

    assert gate._read_mode(png, "3", "") is None


@pytest.mark.skipif(not gate.tesseract_version(), reason="Tesseract is unavailable")
def test_read_mode_real_tesseract_nested_absolute_path() -> None:
    base = "/tmp" if Path("/tmp").is_dir() else None
    with tempfile.TemporaryDirectory(prefix="xplico-nested-", dir=base) as root:
        nested = Path(root) / "nested" / "dir"
        nested.mkdir(parents=True)
        png = blank_png(nested / "test.png")
        words = gate._read_mode(png, "3", "")
        assert words is not None


def test_cached_tesseract_version_probes_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate, "_TESSERACT_VERSION", None)
    calls: list[str] = []

    def fake_version() -> str:
        calls.append("probe")
        return "tesseract 5.3.0"

    monkeypatch.setattr(gate, "tesseract_version", fake_version)

    assert gate._cached_tesseract_version() == "tesseract 5.3.0"
    assert gate._cached_tesseract_version() == "tesseract 5.3.0"
    assert len(calls) == 1


def test_read_modes_cache_key_includes_version_and_filters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    png = tmp_path / "shot.png"
    png.write_bytes(b"ocr-image")
    calls: list[tuple[str, str]] = []

    def fake_filter(path: Path, kind: str) -> Path:
        out = path.with_name(f"{path.stem}-{kind}.png")
        out.write_bytes(path.read_bytes())
        return out

    def fake_read(_png: Path, psm: str, dpi: str) -> tuple[gate.OcrWord, ...]:
        calls.append((psm, dpi))
        return (gate.OcrWord("ok", 90.0, None),)

    monkeypatch.setattr(gate, "_filtered_png", fake_filter)
    monkeypatch.setattr(gate, "_DEFAULT_FILTERED_PNG", fake_filter)
    monkeypatch.setattr(gate, "_read_mode", fake_read)
    monkeypatch.setattr(gate, "_DEFAULT_READ_MODE", fake_read)
    monkeypatch.setattr(gate, "_OCR_CACHE", {})
    monkeypatch.delenv("XPLICO_OCR_CACHE_DIR", raising=False)
    version = {"value": "tesseract 5.3"}
    monkeypatch.setattr(gate, "_cached_tesseract_version", lambda: version["value"])

    reads, failed = gate.read_modes(png)
    assert not failed and len(reads) == len(gate.READS)
    assert len(calls) == len(gate.READS)

    gate.read_modes(png)
    assert len(calls) == len(gate.READS)

    version["value"] = "tesseract 5.4"
    gate.read_modes(png)
    assert len(calls) == 2 * len(gate.READS)

    monkeypatch.setitem(gate._FILTERS, "up2x", "scale=iw*3:ih*3")
    gate.read_modes(png)
    assert len(calls) == 3 * len(gate.READS)


def test_infobrief_long_mandatory_content_stays_in_budget() -> None:
    m = sample_map()
    m["title"] = "a " * 100
    m["brief"]["title"] = m["title"]
    brief = gate.infobrief(m, m["brief"], None)
    assert sum(len(gate.tokenize(line.text)) for line in brief.lines) <= gate.MAX_WORDS
    assert brief.title.endswith("…")
    assert any(line.text == gate.DISCLOSURE for line in brief.lines)


def test_doctor_does_not_call_a_broken_tesseract_available(monkeypatch: pytest.MonkeyPatch) -> None:
    from xplico.explainer import doctor

    monkeypatch.setattr(gate, "tesseract_version", lambda: "")
    assert "unavailable" in doctor._tesseract()
    assert "`xplico explain` exits 2" in doctor._tesseract()
    assert "publishes no infographic" in doctor._tesseract()


CASES = ROOT / "tests" / "data" / "trustworthiness"


def case_brief(slug: str) -> gate.InfographicBrief:
    m = json.loads((CASES / slug / "map.json").read_text())
    board = json.loads((CASES / slug / "board.json").read_text())
    return gate.infobrief(m, m.get("brief"), board, case_sources(slug))


def case_sources(slug: str) -> dict[str, str]:
    if slug == "swarm-116":
        return {"internal/compose/file.go": (CASES / slug / "file.go").read_text()}
    if slug == "librarysync-98":
        path = "backend/src/librarysync/core/next_episode.py"
        return {
            path: (CASES / slug / "head.txt").read_text(),
            "base:" + path: (CASES / slug / "base.txt").read_text(),
        }
    return {}


def links(brief: gate.InfographicBrief) -> set[tuple[str, str, str]]:
    return {(r.source, r.target, r.kind) for r in brief.relations}


def test_structure_librarysync_shows_the_new_call_its_tests_and_the_changed_pick() -> None:
    """Defect: the infographic drew six counts and no structure, so nothing showed how it works."""
    brief = case_brief("librarysync-98")
    assert links(brief) == {
        ("find_next_episodes_bulk", "select_next_episode", "call"),
        ("2 new test calls", "select_next_episode", "call"),
        (
            "Before docs: first episode not in watched_episode_ids.",
            "After docs: next episode after the user's latest watched point.",
            "becomes",
        ),
    }
    legends = [line.text for line in brief.lines if line.role == "legend"]
    assert legends == [gate.MIXED_CALL_LEGEND], "the Before/After arrow is not a call"


def test_structure_keeps_the_headline_whole_by_dropping_look_rows_first() -> None:
    """Defect: the structure brief cut the librarysync headline to '...watched...'."""
    m = json.loads((CASES / "librarysync-98" / "map.json").read_text())
    board = json.loads((CASES / "librarysync-98" / "board.json").read_text())
    brief = case_brief("librarysync-98")
    assert brief.lines[0].text == card.headline(m, board)
    assert not brief.lines[0].text.endswith("…")
    assert gate.LOOK_LABEL not in [line.text for line in brief.lines]


def test_structure_em5756_shows_both_new_calls() -> None:
    assert links(case_brief("em-5756")) == {
        ("noteCommand.multicursor.onComplete", "toggleDropdownActionCreator", "call"),
        ("openCommandCenterCommand.exec", "dismissKeyboardActionCreator", "call"),
    }


def test_structure_without_parsed_calls_uses_grounded_board_groups() -> None:
    """swarm-116 is Go, so the map has no edges; the checked board groups name the mapping."""
    assert links(case_brief("swarm-116")) == {
        ("fileReader", "ReadComposeError", "maps"),
        ("Unmarshal", "ParseComposeError", "maps"),
        ("Decode", "ValidateComposeError", "maps"),
    }


def test_structure_does_not_promote_unchecked_group_titles() -> None:
    m = json.loads((CASES / "swarm-116" / "map.json").read_text())
    board = json.loads((CASES / "swarm-116" / "board.json").read_text())
    for scene in board["scenes"]:
        if scene["type"] == "groups":
            for group in scene["groups"]:
                group["title"] = "Invented relationship"
    assert links(gate.infobrief(m, m.get("brief"), board, case_sources("swarm-116"))) == links(
        case_brief("swarm-116")
    )


def test_before_after_comes_from_code_even_if_board_scenes_are_reversed() -> None:
    m = json.loads((CASES / "librarysync-98" / "map.json").read_text())
    board = json.loads((CASES / "librarysync-98" / "board.json").read_text())
    for scene in board["scenes"]:
        if scene["type"] == "groups":
            for group in scene["groups"]:
                group["title"] = "Invented transition"
                for item in group["items"]:
                    item["text"] = "invented " + item["text"]
    board["scenes"].reverse()
    sources = case_sources("librarysync-98")
    assert any(r.kind == "becomes" for r in gate.structure(m, m.get("brief"), board, sources))
    assert gate.structure(m, m.get("brief"), board, sources) == gate.structure(
        m, m.get("brief"), None, sources
    )


def test_before_after_requires_a_function_docstring_and_removes_its_quotes() -> None:
    m = sample_map()
    file = m["files"][0]
    file["hunks"] = [
        {
            "lines": [
                {"old": 10, "new": 10, "text": "def apply_discount():"},
                {"old": 11, "new": None, "text": '    """old docs."""'},
                {"old": None, "new": 11, "text": '    """new docs."""'},
            ]
        }
    ]
    path = file["path"]
    sources = {
        path: "\n" * 9 + 'def apply_discount():\n    """new docs."""',
        "base:" + path: "\n" * 9 + 'def apply_discount():\n    """old docs."""',
    }
    assert gate._before_after(m, sources) == [
        gate.Relation("Before docs: old docs.", "After docs: new docs.", "becomes")
    ]
    file["hunks"][0]["lines"][0]["text"] = "    if enabled:"
    path = file["path"]
    sources = {
        path: "\n" * 9 + 'def apply_discount():\n    """new docs."""',
        "base:" + path: "\n" * 9 + 'def apply_discount():\n    """old docs."""',
    }
    assert gate._before_after(m, sources) == []


def test_before_after_ignores_empty_docstrings() -> None:
    m = sample_map()
    file = m["files"][0]
    file["hunks"] = [
        {
            "lines": [
                {"old": 2, "new": None, "text": '    """Old docs."""'},
                {"old": None, "new": 2, "text": '    """"""'},
            ]
        }
    ]
    path = file["path"]
    sources = {
        path: 'def apply_discount():\n    """"""\n',
        "base:" + path: 'def apply_discount():\n    """Old docs."""\n',
    }
    assert gate._before_after(m, sources) == []


@pytest.mark.parametrize("comment", ["/*\n{code}\n*/", "`\n{code}\n`"])
def test_go_mapping_excludes_comment_and_string_contents(comment: str) -> None:
    code = "_, err := imaginary()\nif err != nil {\nreturn nil, &ImaginaryError{Err: err}\n}"
    text = "func load() (*File, error) {\n" + comment.format(code=code) + "\nreturn nil, nil\n}"
    m = {
        "files": [
            {
                "path": "file.go",
                "hunks": [
                    {
                        "lines": [
                            {"new": i, "old": None, "text": line}
                            for i, line in enumerate(text.splitlines(), 1)
                        ]
                    }
                ],
            }
        ]
    }
    assert gate._mapping(m, {"file.go": text}) == []


def test_go_mapping_does_not_escape_the_error_branch() -> None:
    text = "func load() (*File, error) {\n_, err := reader()\nif err != nil {\n}\nreturn nil, &WrongError{Err: err}\n}"
    m = {
        "files": [
            {
                "path": "file.go",
                "hunks": [
                    {
                        "lines": [
                            {"new": i, "old": None, "text": line}
                            for i, line in enumerate(text.splitlines(), 1)
                        ]
                    }
                ],
            }
        ]
    }
    assert gate._mapping(m, {"file.go": text}) == []


def test_structure_does_not_join_an_error_with_an_unrelated_go_call() -> None:
    m: dict[str, Any] = {
        "files": [
            {
                "path": "loader.go",
                "hunks": [
                    {
                        "lines": [
                            {"new": 1, "text": "func load() error {"},
                            {"new": 2, "text": "harmless()"},
                            {"new": 3, "text": "if err != nil {"},
                            {"new": 4, "text": "return nil, &WrongError{Err: err}"},
                            {"new": 5, "text": "}"},
                            {"new": 6, "text": "raw, err := l.fileReader(ctx, path)"},
                            {"new": 7, "text": "if err != nil {"},
                            {"new": 8, "text": "return nil, &ReadComposeError{Err: err}"},
                            {"new": 9, "text": "}"},
                        ]
                    }
                ],
            }
        ]
    }
    source = "\n".join(line["text"] for line in m["files"][0]["hunks"][0]["lines"])
    assert gate._mapping(m, {"loader.go": source}) == [
        gate.Relation("fileReader", "ReadComposeError", "maps")
    ]


def test_go_mapping_uses_full_source_context_and_requires_matching_hunk_lines() -> None:
    source = "/*\nfunc imaginary() (*File, error) {\n_, err := reader()\nif err != nil {\nreturn nil, &ImaginaryError{Err: err}\n}\n}\n*/"
    rows = [{"new": i, "old": None, "text": line} for i, line in enumerate(source.splitlines(), 1)][
        1:-1
    ]
    m: dict[str, Any] = {"files": [{"path": "file.go", "hunks": [{"lines": rows}]}]}
    assert gate._mapping(m) == []
    assert gate._mapping(m, {"file.go": source}) == []
    source = source.replace("/*", "  ").replace("*/", "  ")
    assert gate._mapping(m, {"file.go": source}) == [
        gate.Relation("reader", "ImaginaryError", "maps")
    ]
    m["files"][0]["hunks"][0]["lines"][3]["text"] = "return nil, &WrongError{Err: err}"
    assert gate._mapping(m, {"file.go": source}) == []


def test_structure_excludes_name_only_calls_and_test_call_counts() -> None:
    m = call_map(("checkout", "total", "added"), ("test_a", "total", "added"), tests=("test_a",))
    m["edges"][1]["resolution"] = "name"
    assert links(gate.infobrief(m, m["brief"], None)) == {("checkout", "total", "call")}
    m["edges"][0]["resolution"] = "name"
    assert gate.structure(m, m["brief"], None) == ()


@pytest.mark.parametrize("slug", ["librarysync-98", "em-5756", "swarm-116"])
def test_structure_fits_the_budget_and_every_endpoint_is_a_drawn_line(slug: str) -> None:
    brief = case_brief(slug)
    texts = [line.text for line in brief.lines]
    assert sum(len(gate.tokenize(t)) for t in texts) <= gate.MAX_WORDS
    assert len(texts) == len(set(texts))
    for r in brief.relations:
        assert r.source in texts and r.target in texts
    nodes = {line.text for line in brief.lines if line.role == "node"}
    assert nodes == {r.source for r in brief.relations} | {r.target for r in brief.relations}


def call_map(*edges: tuple[str, str, str], tests: tuple[str, ...] = ()) -> dict[str, Any]:
    m = sample_map()
    names = {name for edge in edges for name in edge[:2]}
    m["symbols"] = [
        {
            "id": f"{'tests/test_cart.py' if n in tests else 'cart.py'}::{n}",
            "path": "tests/test_cart.py" if n in tests else "cart.py",
            "qualname": n,
            "kind": "function",
            "status": "added" if n in tests else "modified",
            "span": [1, 2],
            "base_span": [1, 2],
            "added": 1,
            "removed": 0,
            "hunks": [],
            "call_sites": 0,
        }
        for n in sorted(names)
    ]
    path = {s["qualname"]: s["id"] for s in m["symbols"]}
    m["edges"] = [
        {"source": path[a], "target": path[b], "status": status, "resolution": "exact"}
        for a, b, status in edges
    ]
    return m


def test_structure_removed_call_and_kept_calls() -> None:
    m = call_map(("checkout", "apply_discount", "removed"), ("checkout", "total", "kept"))
    brief = gate.infobrief(m, m["brief"], None)
    assert links(brief) == {("checkout", "apply_discount", "removed call")}
    assert ("legend", "Dashed arrows show removed calls") in [
        (line.role, line.text) for line in brief.lines
    ]


def test_structure_counts_distinct_tests_once_for_the_most_tested_target() -> None:
    m = call_map(
        ("checkout", "total", "added"),
        ("test_a", "total", "added"),
        ("test_b", "total", "added"),
        ("test_c", "checkout", "added"),
        ("test_d", "total", "kept"),
        tests=("test_a", "test_b", "test_c", "test_d"),
    )
    brief = gate.infobrief(m, m["brief"], None)
    assert links(brief) == {
        ("checkout", "total", "call"),
        ("2 new test calls", "total", "call"),
    }


def test_structure_caps_production_calls() -> None:
    m = call_map(*[(f"caller{i}", f"callee{i}", "added") for i in range(5)])
    brief = gate.infobrief(m, m["brief"], None)
    assert len(brief.relations) == gate.MAX_CALLS


def test_structure_absent_brief_has_no_count_chips_and_no_relations() -> None:
    m = sample_map()
    brief = gate.infobrief(m, m["brief"], None)
    assert brief.relations == ()
    assert [line.role for line in brief.lines] == ["headline", "label", "row", "verdict", "note"]


def test_brief_json_records_relations(tmp_path: Path) -> None:
    brief = case_brief("librarysync-98")
    payload = json.loads(gate.write_brief_json(brief, tmp_path / "b.json").read_text())
    assert {"from": "find_next_episodes_bulk", "to": "select_next_episode", "kind": "call"} in (
        payload["relations"]
    )


@pytest.mark.parametrize(
    ("brief", "read", "same"),
    [
        ("s1e1", "sle1", True),
        ("s1e1", "siei", False),
        ("s2e3", "s2e8", False),
        ("12", "l2", False),
        ("12", "42", False),
    ],
)
def test_gate_reads_one_as_l_only_inside_letter_and_digit_tokens(
    brief: str, read: str, same: bool
) -> None:
    """Defect: a drawn "s1e1" read as "sle1" in every read, so a correct line was missing."""
    assert gate._match(brief, read) is same


def test_locate_finds_a_node_box_read_with_low_confidence() -> None:
    """Defect: em-5756's top node read at confidence 60, so only its copy in the Look panel was
    found and the gate missed the arrow drawn from the top box."""
    path = "candidates/v2-em-5756-candidate-01"
    reads = session_reads(path)
    brief = session_brief(path)
    places = gate.locate("noteCommand.multicursor.onComplete", reads, gate.code_words(brief))
    tops = sorted(box[1] for box, _ in places)
    assert len(tops) == 2
    assert tops[0] < 230 < tops[1]


def test_locate_ignores_a_weak_word_that_swallowed_a_drawn_line() -> None:
    line = gate.OcrWord("----Papply", 22.0, (440, 331, 509, 49))
    word = gate.OcrWord("apply", 96.0, (800, 331, 149, 49))
    read = gate.OcrRead("psm-3", (line,))
    assert gate.locate("apply", (read,), frozenset()) == []
    assert gate.locate("apply", (gate.OcrRead("psm-3", (word,)),), frozenset()) != []


def test_gate_square_glyph_taller_than_its_line_is_an_icon_but_a_word_is_not() -> None:
    """Defect: a gear icon beside a code name read as "god" in three reads."""
    path = "candidates/v2-librarysync-98-candidate-02"
    base = session_reads(path)
    text = gate.OcrWord("today", 90.0, (1540, 2, 90, 30))

    def extra(*words: gate.OcrWord) -> gate.GateDecision:
        reads = tuple(
            gate.OcrRead(r.mode, (*r.words, *words)) if i < 3 else r for i, r in enumerate(base)
        )
        return gate.score_ocr(reads, session_brief(path))

    gear = gate.OcrWord("god", 90.0, (1440, 0, 77, 77))
    assert "today" in dict(extra(gear, text).invented)
    assert "god" not in dict(extra(gear, text).invented)
    wide = gate.OcrWord("god", 90.0, (1400, 0, 130, 77))
    assert "god" in dict(extra(wide, text).invented)
    lone = gate.OcrWord("if", 90.0, (1440, 0, 30, 30))
    all_reads = tuple(gate.OcrRead(r.mode, (*r.words, lone)) for r in base)
    assert "if" in dict(gate.score_ocr(all_reads, session_brief(path)).invented)
    digit = gate.OcrWord("9", 90.0, (1440, 0, 77, 77))
    assert "9" in dict(extra(digit, text).invented)


@pytest.mark.parametrize("extra", ["9.files", "no", "X", "god"])
def test_gate_stable_foreign_text_is_not_excused_by_box_geometry(extra: str) -> None:
    brief = gate.InfographicBrief("2 files", (gate.BriefLine("chip", "2 files"),))
    words = (
        gate.OcrWord("2", 95, (0, 0, 15, 20)),
        gate.OcrWord("files", 95, (25, 0, 50, 20)),
        gate.OcrWord(extra, 95, (50, 75, 36, 60)),
        gate.OcrWord("files", 95, (100, 100, 50, 20)),
    )
    reads = tuple(gate.OcrRead(str(i), words) for i in range(4))
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "invented"
    assert gate.tokenize(extra)[0] in dict(decision.invented)


@pytest.mark.parametrize(
    "expected,actual", [("untested code", "tested code"), ("2 files removed", "2 files moved")]
)
def test_gate_rejects_stable_words_that_change_meaning(expected: str, actual: str) -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("row", expected),))
    decision = gate.score_ocr(tuple(read(actual, str(i), 95) for i in range(4)), brief)
    assert decision.verdict == "invented"


@pytest.mark.parametrize(
    "actual", ["Tests no passed no CI", "Tests passed no no CI", "Tests passed noci noci"]
)
def test_gate_accounts_for_extra_occurrences_of_allowed_words(actual: str) -> None:
    brief = gate.InfographicBrief(
        "t", (gate.BriefLine("row", "Tests passed"), gate.BriefLine("chip", "no CI"))
    )
    decision = gate.score_ocr(tuple(read(actual, str(i), 95) for i in range(4)), brief)
    assert decision.verdict != "pass"


@pytest.mark.parametrize(("text", "verdict"), [("2 files", "pass"), ("9 files", "invented")])
def test_gate_checks_grounded_text_when_there_are_no_relations(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str, verdict: str
) -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("chip", "2 files"),))
    monkeypatch.setattr(gate, "tesseract_version", lambda: "test")
    monkeypatch.setattr(gate, "_read_mode", lambda *args: read(text, "test").words)
    decision = gate.gate(tmp_path / "card.png", brief)
    assert decision.verdict == verdict
    if verdict == "pass":
        assert decision.detail["relations"] == []


def test_gate_noise_ocr_box_does_not_erase_drawn_connector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    boxes = [(30, 30, 36, 20), (150, 30, 36, 20)]
    rgb = np.ones((210, 220, 3), dtype=np.float32)
    rgb[39:42, 66:150] = (0.1, 0.1, 0.1)
    brief = gate.InfographicBrief(
        "t",
        (gate.BriefLine("node", "alpha"), gate.BriefLine("node", "beta")),
        (gate.Relation("alpha", "beta", "call"),),
    )
    alpha = gate.OcrWord("alpha", 96.0, boxes[0])
    beta = gate.OcrWord("beta", 96.0, boxes[1])
    noise = gate.OcrWord("x", 83.0, (80, 32, 40, 16))
    reads = (
        gate.OcrRead("psm-3", (alpha, beta, noise)),
        *(gate.OcrRead(mode, (alpha, beta)) for mode in ("psm-11", "psm-4-ink", "psm-3-up2x")),
    )
    assert gate.score_ocr(reads, brief).verdict == "pass"
    monkeypatch.setattr(gate, "tesseract_version", lambda: "test")
    monkeypatch.setattr(gate, "read_modes", lambda png: (reads, []))
    monkeypatch.setattr(diagram, "decode_rgb", lambda png: rgb)
    decision = gate.gate(tmp_path / "diagram.png", brief)
    assert decision.verdict == "pass", decision
    assert decision.detail["relations"][0]["drawn"] is True


def decorative_x_rgb() -> npt.NDArray[np.float32]:
    rgb = np.ones((120, 260, 3), dtype=np.float32)
    left, top, width, height = (100, 35, 60, 60)
    yy, xx = np.mgrid[top : top + height, left : left + width]
    diagonal = np.hypot(width, height)
    one = np.abs((yy - top) * width - (xx - left) * height) / diagonal
    other = np.abs((yy - top) * width + (xx - left) * height - width * height) / diagonal
    stroke = (one <= 8) | (other <= 8)
    rgb[top : top + height, left : left + width][stroke] = (0.1, 0.1, 0.1)
    return rgb


@pytest.mark.parametrize("modes_with_x", [1, 6], ids=["isolated", "stable"])
def test_gate_decorative_x_is_masked_flat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, modes_with_x: int
) -> None:
    boxes = [(20, 45, 60, 32), (180, 45, 60, 32)]
    rgb = decorative_x_rgb()
    alpha = gate.OcrWord("alpha", 96.0, boxes[0])
    beta = gate.OcrWord("beta", 96.0, boxes[1])
    noise = gate.OcrWord("X", 87.0, (100, 35, 60, 60))
    brief = gate.InfographicBrief(
        "t",
        (gate.BriefLine("node", "alpha"), gate.BriefLine("node", "beta")),
        (gate.Relation("alpha", "beta", "call"),),
    )
    reads = tuple(
        gate.OcrRead(f"mode-{i}", (alpha, beta, noise) if i < modes_with_x else (alpha, beta))
        for i in range(len(gate.READS))
    )
    assert gate.score_ocr(reads, brief).verdict == "pass"
    monkeypatch.setattr(gate, "tesseract_version", lambda: "test")
    monkeypatch.setattr(gate, "read_modes", lambda png: (reads, []))
    monkeypatch.setattr(diagram, "decode_rgb", lambda png: rgb)
    decision = gate.gate(tmp_path / "diagram.png", brief)
    assert decision.verdict == "flat", decision
    assert decision.detail["relations"][0]["drawn"] is False


@pytest.mark.parametrize("color", [(0.1, 0.1, 0.1), (0.25, 0.69, 0.95)])
@pytest.mark.parametrize("orientation", ["horizontal", "vertical", "narrow horizontal"])
def test_solid_panel_is_not_a_connector(color: tuple[float, ...], orientation: str) -> None:
    boxes = [(30, 30, 36, 20), (150, 30, 36, 20)]
    if orientation == "vertical":
        boxes[1] = (30, 150, 36, 20)
    rgb = np.ones((210, 220, 3), dtype=np.float32)
    if orientation == "narrow horizontal":
        rgb[28:52, 10:210] = color
    else:
        rgb[10:195, 10:210] = color
    labels = diagram.label(diagram.ink_mask(rgb, boxes))
    assert not diagram.link(labels, boxes[0], boxes[1], 20).drawn
    midpoint = (30, 90, 36, 20) if orientation == "vertical" else (90, 30, 36, 20)
    x, y, w, h = midpoint
    rgb[y + 2 : y + h - 2, x + 2 : x + w - 2 : 4] = 1
    labels = diagram.label(diagram.ink_mask(rgb, [*boxes, midpoint]))
    assert not diagram.link(labels, boxes[0], boxes[1], 20).drawn

    rgb.fill(1)
    (left, top, width, height), (right, bottom, _, _) = boxes
    if orientation == "vertical":
        rgb[top + height : bottom, left + 17 : left + 20] = color
    else:
        rgb[top + 9 : top + 12, left + width : right] = color
    labels = diagram.label(diagram.ink_mask(rgb, boxes))
    assert diagram.link(labels, boxes[0], boxes[1], 20).drawn


def test_go_mapping_rejects_multiple_assignment_expressions() -> None:
    text = "func load() (*File, error) {\nresult, err := getValue(), fail()\nif err != nil {\nreturn nil, &LoadError{Err: err}\n}\n}"
    m = {
        "files": [
            {
                "path": "file.go",
                "hunks": [
                    {
                        "lines": [
                            {"new": i, "old": None, "text": line}
                            for i, line in enumerate(text.splitlines(), 1)
                        ]
                    }
                ],
            }
        ]
    }
    assert gate._mapping(m, {"file.go": text}) == []


def test_ocr_recombines_split_words_before_counting_individual_tokens() -> None:
    br = gate.InfographicBrief(
        "checkout counter",
        (
            gate.BriefLine("headline", "checkout counter"),
            gate.BriefLine("verdict", "check result"),
        ),
    )
    reads = tuple(read("check out counter check result", str(i)) for i in range(4))
    assert gate.score_ocr(reads, br).verdict == "pass"


def test_ocr_requires_each_duplicate_line_occurrence() -> None:
    br = gate.InfographicBrief(
        "Tests passed",
        (
            gate.BriefLine("headline", "Tests passed"),
            gate.BriefLine("verdict", "Tests passed"),
        ),
    )
    reads = tuple(read("Tests passed", str(i)) for i in range(4))
    assert gate.score_ocr(reads, br).verdict == "missing"


def test_before_after_rejects_function_like_text_inside_a_multiline_string() -> None:
    m = sample_map()
    file = m["files"][0]
    file["hunks"] = [
        {
            "lines": [
                {"old": 10, "new": 10, "text": "def apply_discount():"},
                {"old": 11, "new": None, "text": '    """old docs."""'},
                {"old": None, "new": 11, "text": '    """new docs."""'},
            ]
        }
    ]
    old = (
        "def outer():\n    value = '''\n"
        + "\n" * 7
        + 'def apply_discount():\n    """old docs."""\n'
        + "'''"
    )
    sources = {file["path"]: old.replace("old docs", "new docs"), "base:" + file["path"]: old}
    assert gate._before_after(m, sources) == []


def test_before_after_does_not_pair_an_outer_doc_with_an_inner_doc() -> None:
    m = sample_map()
    old = (
        "\n" * 9
        + 'def apply_discount():\n    """Old outer docs."""\n    def inner():\n        """Inner docs."""\n        pass\n'
    )
    new = old.replace('    """Old outer docs."""\n', "")
    rows = [
        {"old": i, "new": i if i < 11 else i - 1, "text": line}
        for i, line in enumerate(old.splitlines(), 1)
    ]
    rows[10]["new"] = None
    m["files"][0]["hunks"] = [{"lines": rows}]
    path = m["files"][0]["path"]
    assert gate._before_after(m, {path: new, "base:" + path: old}) == []


def test_ocr_split_words_use_their_line_context() -> None:
    br = gate.InfographicBrief(
        "checkout counter",
        (
            gate.BriefLine("headline", "checkout counter"),
            gate.BriefLine("verdict", "check out result"),
        ),
    )
    reads = tuple(read("check out counter check out result", str(i)) for i in range(4))
    assert gate.score_ocr(reads, br).verdict == "pass"


def test_ocr_does_not_merge_numeric_facts() -> None:
    br = gate.InfographicBrief("CI", (gate.BriefLine("chip", "CI 1/1 passed"),))
    reads = tuple(read("CI 11 passed", str(i), 95) for i in range(4))
    assert gate.score_ocr(reads, br).verdict == "invented"


@pytest.mark.parametrize("wrapper_added", [True, False])
def test_go_mapping_preserves_leading_blank_source_lines(wrapper_added: bool) -> None:
    text = "\n\nfunc load() (*File, error) {\nraw, err := reader()\nif err != nil {\nreturn nil, &LoadError{Err: err}\n}\n}"
    rows = [
        {"new": i, "old": None if (i == 6 if wrapper_added else i == 4) else i, "text": line}
        for i, line in enumerate(text.splitlines(), 1)
    ]
    m = {"files": [{"path": "file.go", "hunks": [{"lines": rows}]}]}
    assert gate._mapping(m, {"file.go": text}) == (
        [gate.Relation("reader", "LoadError", "maps")] if wrapper_added else []
    )


def test_ocr_does_not_merge_compact_numeric_facts() -> None:
    br = gate.InfographicBrief("CI", (gate.BriefLine("chip", "CI1/1 passed"),))
    reads = tuple(read("CI11 passed", str(i), 95) for i in range(4))
    assert gate.score_ocr(reads, br).verdict == "invented"
