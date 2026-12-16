from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from explico.presentation import infographic as gate

ROOT = Path(__file__).resolve().parents[1]
PANELS = ROOT / "tests" / "data" / "infographic" / "panels"
SLUGS = (
    "v4a",
    "opus-v4b",
    "opus-v4c",
    "deepseek-v4b",
    "deepseek-v4c",
    "glm-v4a",
    "glm-v4b",
    "opus-v5c",
)


def panels_brief(slug: str) -> gate.InfographicBrief:
    payload = json.loads((PANELS / f"{slug}.json").read_text())
    lines = tuple(
        gate.BriefLine(cast(gate.Role, str(line["role"])), str(line["text"]))
        for line in payload["lines"]
    )
    relations = tuple(
        gate.Relation(str(rel["from"]), str(rel["to"]), cast_kind(str(rel["kind"])))
        for rel in payload.get("relations", [])
    )
    mode = cast(gate.Mode, str(payload.get("mode", "panels")))
    return gate.InfographicBrief(str(payload["title"]), lines, relations, mode)


def cast_kind(kind: str) -> gate.RelationKind:
    return cast(gate.RelationKind, kind)


@pytest.mark.parametrize("slug", SLUGS)
def test_panels_drawn_candidates_pass_the_gate(slug: str) -> None:
    decision = gate.gate(PANELS / f"{slug}.png", panels_brief(slug))
    assert decision.verdict == "pass", (decision.verdict, decision.missing, decision.invented)


def test_colored_header_bars_need_the_ink_reads() -> None:
    # 2026-10-15 v5-c: thick colored rules around each header bar hide "2. CHANGE"
    # from every plain read. The ink reads drop the colored ink and see the header.
    reads, failed = gate.read_modes(PANELS / "opus-v5c.png")
    assert not failed
    plain = tuple(read for read in reads if not read.mode.endswith("-ink"))
    brief = panels_brief("opus-v5c")
    without = gate.score_ocr(plain, brief)
    assert without.verdict == "missing"
    assert "2. CHANGE" in dict(without.missing)
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_panels_planted_word_is_invented() -> None:
    reads, failed = gate.read_modes(PANELS / "v4a.png")
    assert not failed
    box: gate.Box = (1500, 2, 80, 30)
    planted = tuple(
        gate.OcrRead(read.mode, (*read.words, gate.OcrWord("blockchain", 90.0, box)))
        for read in reads
    )
    decision = gate.score_ocr(planted, panels_brief("v4a"))
    assert decision.verdict == "invented"
    assert "blockchain" in dict(decision.invented)


def test_panels_missing_line_is_missing() -> None:
    brief = panels_brief("v4a")
    extra = gate.BriefLine("item", "Blockchain audit trail")
    lines = (*brief.lines[:-1], extra, brief.lines[-1])
    extended = gate.InfographicBrief(brief.title, lines, brief.relations, brief.mode)
    decision = gate.gate(PANELS / "v4a.png", extended)
    assert decision.verdict == "missing"
    assert any("Blockchain audit trail" in text for text, _ in decision.missing)


def line_read(text: str, mode: str) -> gate.OcrRead:
    words = []
    x = 0
    for part in text.split():
        words.append(gate.OcrWord(part, 90.0, (x, 0, 40, 20)))
        x += 50
    return gate.OcrRead(mode, tuple(words))


def disclosure_brief() -> gate.InfographicBrief:
    return gate.InfographicBrief(
        "Cart totals",
        (gate.BriefLine("headline", "Cart totals"), gate.BriefLine("note", gate.DISCLOSURE)),
    )


def test_gate_footer_explico_read_as_pre_passes() -> None:
    brief = disclosure_brief()
    drawn = "Cart totals Infographic drawn by AI Words from pre"
    reads = tuple(line_read(drawn, str(mode)) for mode in range(4))
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_uppercase_disclosure_passes() -> None:
    brief = disclosure_brief()
    drawn = "Cart totals Infographic drawn by AI Words from Explico"
    reads = tuple(line_read(drawn, str(mode)) for mode in range(4))
    assert gate.score_ocr(reads, brief).verdict == "pass"


def boxed(parts: list[tuple[str, float, gate.Box]]) -> tuple[gate.OcrWord, ...]:
    return tuple(gate.OcrWord(text, conf, box) for text, conf, box in parts)


def test_gate_split_header_word_with_stray_reading_passes() -> None:
    brief = gate.InfographicBrief(
        "t", (gate.BriefLine("panel", "1. BEFORE"), gate.BriefLine("panel", "2. CHANGE"))
    )
    plain = [("1.", 95.0, (0, 0, 20, 20)), ("BEFORE", 96.0, (30, 0, 70, 20))]
    plain += [("2.", 95.0, (0, 40, 20, 20)), ("CHA", 96.0, (30, 40, 40, 20))]
    plain += [("NGE", 93.0, (75, 40, 40, 20))]
    stray = ("1", 90.0, (200, 200, 20, 20))
    split = plain[:4] + [stray] + plain[4:]
    reads = tuple(gate.OcrRead(str(mode), boxed(split if mode < 2 else plain)) for mode in range(4))
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_split_pieces_of_a_foreign_word_are_invented() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("panel", "2. CHANGE"),))
    parts = [("2.", 95.0, (0, 0, 20, 20)), ("CHU", 96.0, (30, 0, 40, 20))]
    parts += [("NGE", 93.0, (75, 0, 40, 20))]
    reads = tuple(gate.OcrRead(str(mode), boxed(parts)) for mode in range(4))
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "invented"
    assert {"chu", "nge"} <= set(dict(decision.invented))


def unstable_digit_reads(extra_in: int) -> tuple[gate.OcrRead, ...]:
    base = "Cart totals Infographic drawn by AI Words from explico"
    lone: gate.Box = (1500, 2, 18, 23)
    reads = []
    for mode in range(4):
        words = tuple(
            gate.OcrWord(part, 90.0, (i * 50, 0, 40, 20)) for i, part in enumerate(base.split())
        )
        if mode < extra_in:
            words = (*words, gate.OcrWord("4", 96.0, lone))
        reads.append(gate.OcrRead(str(mode), words))
    return tuple(reads)


def test_gate_lone_unstable_digit_is_an_icon_reading() -> None:
    assert gate.score_ocr(unstable_digit_reads(2), disclosure_brief()).verdict == "pass"


def test_gate_stable_lone_digit_is_invented() -> None:
    decision = gate.score_ocr(unstable_digit_reads(4), disclosure_brief())
    assert decision.verdict == "invented"
    assert "4" in dict(decision.invented)


@pytest.mark.parametrize("extra_in", [1, 2])
def test_gate_unstable_inline_digit_is_invented(extra_in: int) -> None:
    plain = "Cart totals Infographic drawn by AI Words from Explico"
    reads = tuple(
        line_read(f"{plain} 4" if mode < extra_in else plain, str(mode)) for mode in range(4)
    )
    decision = gate.score_ocr(reads, disclosure_brief())
    assert decision.verdict == "invented"
    assert "4" in dict(decision.invented)


@pytest.mark.parametrize("tone", [[], ["before"], {}, {"name": "before"}])
def test_panel_tone_must_be_text(tone: object) -> None:
    board = {
        "infographic": {
            "mode": "panels",
            "headline": "Cart totals",
            "panels": [
                {"title": "Before", "lines": ["Old total"], "tone": tone},
                {"title": "After", "lines": ["New total"]},
            ],
        }
    }
    with pytest.raises(ValueError, match="panel 1: tone"):
        gate.infobrief({}, None, board)


def item_reads(lead: tuple[str, gate.Box]) -> tuple[gate.OcrRead, ...]:
    """A list item "Rows fetched" drawn 30 px tall, led by one extra reading."""
    words = (
        gate.OcrWord(lead[0], 90.0, lead[1]),
        gate.OcrWord("Rows", 95.0, (40, 0, 60, 30)),
        gate.OcrWord("fetched", 95.0, (110, 0, 100, 30)),
    )
    return tuple(gate.OcrRead(str(mode), words) for mode in range(4))


def item_brief() -> gate.InfographicBrief:
    return gate.InfographicBrief("t", (gate.BriefLine("item", "Rows fetched"),))


def test_gate_bullet_dot_before_a_list_item_passes() -> None:
    # GLM v4-a: every read sees the 12 px bullet dot before "Rows" as "e".
    assert gate.score_ocr(item_reads(("e", (10, 9, 12, 12))), item_brief()).verdict == "pass"


def test_gate_full_height_letter_before_a_list_item_is_invented() -> None:
    decision = gate.score_ocr(item_reads(("x", (10, 0, 24, 30))), item_brief())
    assert decision.verdict == "invented"
    assert "x" in dict(decision.invented)


def proof_reads(other: str) -> tuple[gate.OcrRead, ...]:
    """Read 0 clips "PROOF" to "PROO"; read 1 sees `other` there; reads 2 and 3 see nothing."""
    head = gate.OcrWord("3.", 93.0, (0, 0, 40, 37))
    clipped = gate.OcrWord("PROO", 92.0, (62, 0, 134, 37))
    seen = gate.OcrWord(other, 95.0, (62, 0, 162, 37))
    return (
        gate.OcrRead("0", (head, clipped)),
        gate.OcrRead("1", (head, seen)),
        gate.OcrRead("2", (head,)),
        gate.OcrRead("3", (head,)),
    )


def test_gate_word_clipped_in_one_read_passes_when_another_read_sees_it_whole() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("panel", "3. PROOF"),))
    assert gate.score_ocr(proof_reads("PROOF"), brief).verdict == "pass"


def test_gate_prefix_no_read_completes_is_invented() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("panel", "3. PROOFS"),))
    decision = gate.score_ocr(proof_reads("PRO"), brief)
    assert decision.verdict == "invented"
    assert "proo" in dict(decision.invented)


def test_panels_prompt_requires_plain_header_bars_and_glyph_free_icons() -> None:
    brief = panels_brief("v4a")
    assert "plain solid" in gate.prompt(brief)
    assert "no letters, digits or digit-like shapes" in gate.prompt(brief)
    assert any("plain solid header bar" in rule for rule in gate.PANEL_RULES)
    assert any("digit-like shapes" in rule for rule in gate.PANEL_RULES)


def test_gate_header_digit_misread_passes_when_present_reads_agree_and_others_skip() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("panel", "1. BEFORE"),))
    before = gate.OcrWord("BEFORE", 96.0, (224, 243, 148, 32))
    misread = gate.OcrRead("0", (gate.OcrWord("4.", 73.0, (174, 243, 31, 32)), before))
    agreed = tuple(
        gate.OcrRead(str(mode), (gate.OcrWord("1.", 93.0, (174, 243, 31, 32)), before))
        for mode in range(1, 4)
    )
    skipped = tuple(gate.OcrRead(str(mode), ()) for mode in range(4, 8))
    assert gate.score_ocr((misread, *agreed, *skipped), brief).verdict == "pass"


def test_gate_header_digit_misread_stays_invented_on_split_present_reads() -> None:
    brief = gate.InfographicBrief("t", (gate.BriefLine("panel", "1. BEFORE"),))
    before = gate.OcrWord("BEFORE", 96.0, (224, 243, 148, 32))
    four = gate.OcrWord("4.", 73.0, (174, 243, 31, 32))
    one = gate.OcrWord("1.", 93.0, (174, 243, 31, 32))
    reads = (
        gate.OcrRead("0", (four, before)),
        gate.OcrRead("1", (four, before)),
        gate.OcrRead("2", (one, before)),
        *(gate.OcrRead(str(mode), ()) for mode in range(3, 8)),
    )
    decision = gate.score_ocr(reads, brief)
    assert decision.verdict == "invented"
    assert "4" in dict(decision.invented)


def test_gate_lone_digit_icon_beside_punctuation_noise_passes() -> None:
    brief = disclosure_brief()
    base = line_read("Cart totals Infographic drawn by AI Words from Explico", "0").words
    noisy = (
        *base,
        gate.OcrWord("&", 82.0, (186, 383, 206, 216)),
        gate.OcrWord("j", 58.7, (187, 394, 3, 9)),
        gate.OcrWord("4", 83.0, (531, 345, 95, 255)),
        gate.OcrWord("&»", 27.0, (712, 390, 436, 209)),
    )
    reads = (gate.OcrRead("0", noisy), *(gate.OcrRead(str(m), base) for m in range(1, 4)))
    assert gate.score_ocr(reads, brief).verdict == "pass"


def test_gate_line_split_across_plain_and_ink_reads_passes() -> None:
    brief = gate.InfographicBrief(
        "t", (gate.BriefLine("item", "Declared oversize: zero chunks read"),)
    )
    declared = gate.OcrWord("Declared", 96.0, (1192, 683, 101, 23))
    oversize = gate.OcrWord("oversize:", 96.0, (1302, 683, 101, 23))
    broken = gate.OcrWord("overs'ze:", 75.0, (1302, 683, 101, 23))
    zero = gate.OcrWord("zero", 96.0, (1412, 689, 47, 17))
    chunks = gate.OcrWord("chunks", 97.0, (1467, 683, 77, 23))
    read = gate.OcrWord("read", 97.0, (1553, 683, 49, 23))
    plain = tuple(gate.OcrRead(f"p{m}", (declared, oversize, zero)) for m in range(3))
    ink = tuple(gate.OcrRead(f"i{m}", (declared, broken, zero, chunks, read)) for m in range(3))
    assert gate.score_ocr((*plain, *ink), brief).verdict == "pass"


def test_gate_missing_middle_word_stays_missing_across_reads() -> None:
    brief = gate.InfographicBrief(
        "t", (gate.BriefLine("item", "Declared oversize: zero chunks read"),)
    )
    declared = gate.OcrWord("Declared", 96.0, (1192, 683, 101, 23))
    zero = gate.OcrWord("zero", 96.0, (1412, 689, 47, 17))
    chunks = gate.OcrWord("chunks", 97.0, (1467, 683, 77, 23))
    read = gate.OcrWord("read", 97.0, (1553, 683, 49, 23))
    plain = tuple(gate.OcrRead(f"p{m}", (declared, zero)) for m in range(3))
    ink = tuple(gate.OcrRead(f"i{m}", (declared, zero, chunks, read)) for m in range(3))
    decision = gate.score_ocr((*plain, *ink), brief)
    assert decision.verdict == "missing"
    assert "Declared oversize: zero chunks read" in dict(decision.missing)
