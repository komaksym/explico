"""Visual-first README checks: hero, demo preview, worked example, diagrams, and receipts."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README_PATH = ROOT / "README.md"
MEDIA = ROOT / "docs" / "media" / "readme"
DEMO_URL = "https://github.com/komaksym/xplico/releases/latest/download/xplico-demo-12s.mp4"
RAW = "https://raw.githubusercontent.com/komaksym/xplico/main/"
BLOB = "https://github.com/komaksym/xplico/blob/main/"

PALETTE_BLOCK = (
    "- Primary: Warm pastels, soft saturated colors, craft paper tones\n"
    "- Background: Light cream (#FFF8F0), textured paper (#F5F0E6)\n"
    "- Accents: Bold highlights, construction paper colors"
)
PALETTE_HEXES = ("#FFF8F0", "#F5F0E6", "#B8E0D2", "#FAD6C0", "#FBE8A6", "#1E293B")


def _readme() -> str:
    return README_PATH.read_text(encoding="utf-8")


def _strip_details(text: str) -> str:
    while True:
        updated = re.sub(r"<details\b[^>]*>.*?</details>", "", text, flags=re.S | re.I)
        if updated == text:
            return text
        text = updated


def _visible_plain_text(text: str) -> str:
    text = _strip_details(text)
    text = re.sub(r"```[a-z]*", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#*_>`|~]", " ", text)
    return text


def _word_tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'’./:_-]*", text)


def _jpeg_size(data: bytes) -> tuple[int, int]:
    assert data[:2] == b"\xff\xd8", "not a JPEG"
    index = 2
    while index < len(data):
        assert data[index] == 0xFF, "corrupt JPEG marker"
        marker = data[index + 1]
        index += 2
        if marker in (0xD8, 0xD9):
            continue
        length = int.from_bytes(data[index : index + 2], "big")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            height = int.from_bytes(data[index + 3 : index + 5], "big")
            width = int.from_bytes(data[index + 5 : index + 7], "big")
            return width, height
        index += length
    raise AssertionError("JPEG has no SOF marker")


class _BodyText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.in_body = False
        self.skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body":
            self.in_body = True
        if tag in ("style", "script", "head", "title"):
            self.skip += 1
        if tag == "svg":
            self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("style", "script", "head", "title") and self.skip:
            self.skip -= 1
        if tag == "svg" and self.depth:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.in_body and not self.skip and not self.depth:
            self.parts.append(data)


def _prompt_words(prompt: str) -> tuple[int, list[str]]:
    match = re.search(r"## On-image text \((\d+) words?\):", prompt)
    assert match, "prompt needs an On-image text (N words) section"
    declared = int(match.group(1))
    section = prompt[match.end() :]
    end = section.find("\n## ")
    if end != -1:
        section = section[:end]
    words: list[str] = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("- "):
            continue
        _, _, body = line.partition(":")
        assert body, line
        words.extend(body.split())
    return declared, words


def test_readme_hero_is_preserved_and_demo_preview_is_immediately_linked() -> None:
    text = _readme()
    hero_start = text.index("<picture>")
    hero_end = text.index("</picture>")
    hero = text[hero_start:hero_end]
    assert f'srcset="{RAW}docs/images/xplico-hero-dark.png"' in hero
    assert f'srcset="{RAW}docs/images/xplico-hero-light.png"' in hero
    assert f'src="{RAW}docs/images/xplico-hero-light.png"' in hero
    assert f'<a href="{DEMO_URL}">' in text[max(0, hero_start - 100) : hero_start]
    for name in ("xplico-hero-dark.png", "xplico-hero-light.png"):
        assert (ROOT / "docs/images" / name).is_file()

    preview_url = f"{RAW}docs/media/readme/demo-12s-preview.jpg"
    preview_anchor = f'<a href="{DEMO_URL}">'
    after_hero = text[hero_end:]
    assert preview_anchor in after_hero
    between = after_hero[: after_hero.index("<img", after_hero.index(preview_anchor))]
    assert preview_url in after_hero
    assert "## " not in between
    bridge = re.sub(r"</?(?:picture|a)(?:\s[^>]*)?>", "", between).strip()
    assert bridge == "", bridge
    assert text.count(DEMO_URL) == 2

    preview = MEDIA / "demo-12s-preview.jpg"
    data = preview.read_bytes()
    width, height = _jpeg_size(data)
    assert width >= 1400 and width > height
    provenance = json.loads((MEDIA / "demo-12s-preview.provenance.json").read_text())
    assert provenance["demo_url"] == DEMO_URL
    assert provenance["duration_seconds"] == 12
    assert len(provenance["frames_seconds"]) == 3
    assert provenance["image_path"] == "docs/media/readme/demo-12s-preview.jpg"
    assert provenance["image_sha256"] == hashlib.sha256(data).hexdigest()
    assert provenance["source_pr"] == "https://github.com/vllm-project/vllm/pull/71659"


def test_readme_has_no_relative_or_missing_media_targets() -> None:
    text = _readme()
    html_targets = re.findall(r'(?:src|href)="([^"]+)"', text)
    assert html_targets, "README should use explicit absolute HTML media links"
    for target in html_targets:
        assert target.startswith("https://"), target
        for prefix in (RAW, BLOB):
            if target.startswith(prefix):
                relative = target.removeprefix(prefix).split("#", 1)[0].split("?", 1)[0]
                assert (ROOT / relative).is_file(), target
    for match in re.finditer(r"<img\b[^>]*>", text):
        tag = match.group(0)
        alt = re.search(r'alt="([^"]+)"', tag)
        assert alt and len(alt.group(1)) >= 24, tag
    assert "<style" not in text.lower() and "style=" not in text.lower()


def test_readme_keeps_core_content_visible_and_folds_advanced_details() -> None:
    text = _readme()
    visible = _strip_details(text)
    plain = _visible_plain_text(text)
    words = _word_tokens(plain)
    assert 250 <= len(words) <= 850, f"visible README word count {len(words)}"

    visible_prompt = re.search(r"```text\n(.*?)\n\s*```", visible, re.S)
    assert visible_prompt, "copyable agent prompt must stay visible"
    assert len(visible_prompt.group(1).split()) <= 55
    assert re.search(r"```sh\n", visible), "copyable shell commands must stay visible"
    install = (
        "uv tool install --python 3.12 --with-executables-from playwright "
        '"xplico[video] @ git+https://github.com/komaksym/xplico"'
    )
    assert install in " ".join(visible.replace("\\\n", " ").split())
    assert "playwright install chromium" in visible
    assert "xplico doctor" in visible
    assert "https://github.com/marshmallow-code/webargs/pull/832" in visible
    assert "## Limits" in visible or "## What is checked, what you judge" in visible
    assert "does not prove" in visible.lower() or "do not prove" in visible.lower()

    assert text.count("<details>") >= 2
    summaries = re.findall(r"<summary>(.*?)</summary>", text, re.S)
    assert len(summaries) == text.count("<details>")
    assert all("".join(summary.split()) for summary in summaries)
    for advanced in (
        "xplico audit",
        "uv sync --extra video --extra voice --group voice-model",
        "https://code.claude.com/docs/en/authentication",
    ):
        assert advanced in text, advanced
        assert advanced not in visible, f"{advanced!r} should be folded, not visible"
    assert visible.count("## ") >= 5


def test_readme_embeds_checked_workflow_and_judgment_infographics() -> None:
    text = _readme()
    expected = {
        "workflow": 40,
        "verification": 40,
    }
    for slug, budget in expected.items():
        image_rel = f"docs/media/readme/{slug}.jpg"
        image_url = f"{RAW}{image_rel}"
        assert image_url in text, image_url
        image = ROOT / image_rel
        html_path = MEDIA / f"{slug}.html"
        receipt_path = MEDIA / f"{slug}.jpg.receipt.json"
        prompt_path = ROOT / "prompts" / f"readme-{slug}.md"
        for path in (image, html_path, receipt_path, prompt_path):
            assert path.is_file(), path

        data = image.read_bytes()
        assert _jpeg_size(data) == (1920, 1080)
        receipt = json.loads(receipt_path.read_text())
        prompt = prompt_path.read_text()
        html = html_path.read_text()

        assert receipt["skill"] == "baoyu-infographic"
        assert receipt["backend"].startswith("agent-drawn-html-jpeg")
        assert receipt["style"] == "craft-handmade"
        assert receipt["layout"] == "bento-grid"
        assert receipt["aspect_ratio"] == "16:9"
        assert receipt["source"] == f"docs/media/readme/{slug}.html"
        assert receipt["prompt_path"] == f"prompts/readme-{slug}.md"
        assert receipt["image_path"] == image_rel
        assert (ROOT / receipt["source"]).is_file()
        assert len(receipt["purpose"]) >= 20
        assert len(receipt["visual_note"]) >= 20
        assert len(receipt["user_approval"]) >= 20
        assert "renderer" in receipt
        assert receipt["image_sha256"] == hashlib.sha256(data).hexdigest()
        assert receipt["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()
        created = datetime.fromisoformat(receipt["created_at"])
        assert created.tzinfo is not None

        declared, words = _prompt_words(prompt)
        assert declared == len(words) == receipt["word_count"]
        assert 10 <= declared <= budget <= 40
        assert len([w for w in words if re.search(r"\d", w)]) <= 1
        assert not any(w.lower().startswith(("http", "www.")) for w in words)
        assert not any("/" in w or ".py" in w or ".json" in w for w in words)
        title_line = next(
            line for line in prompt.splitlines() if line.strip().startswith("- Title:")
        )
        assert len(title_line.split(":", 1)[1].split()) <= 5
        label_lines = [line for line in prompt.splitlines() if line.strip().startswith("- Panel ")]
        assert len({line.split(":", 1)[0].split()[2] for line in label_lines}) <= 3
        for line in label_lines:
            if " label:" in line:
                assert len(line.split(" label:", 1)[1].split()) <= 4, line

        parsed = _BodyText()
        parsed.feed(html)
        visible_words = re.findall(r"\S+", " ".join(parsed.parts))
        assert Counter(visible_words) == Counter(words), (slug, visible_words, words)
        assert PALETTE_BLOCK in prompt and PALETTE_BLOCK in html
        for hex_code in PALETTE_HEXES:
            assert hex_code.lower() in prompt.lower(), (slug, hex_code)
            assert hex_code.lower() in html.lower(), (slug, hex_code)
        assert re.search(r"<html[^>]*\blang=\"en\"", html)
        assert re.search(r'<meta[^>]+name="viewport"', html)
        assert not re.search(r'\b(?:src|href)\s*=\s*["\']https?://', html)
        assert not re.search(r"@import|url\(\s*['\"]?https?://", html)
        assert "<script" not in html.lower()


def test_readme_worked_example_is_a_real_captured_run_with_provenance() -> None:
    text = _readme()
    worked = text[text.index("## Worked example") :]
    worked = worked[: worked.find("\n## ", 1)]
    assert "marshmallow-code/webargs#832" in worked
    assert "https://github.com/marshmallow-code/webargs/pull/832" in worked
    assert f"{RAW}docs/media/readme/worked-example.jpg" in worked
    assert "empty_value" in worked and '"1,,3"' in worked
    assert "[1, 0, 3]" in worked and "(1, 0, 3)" in worked
    assert "src/webargs/fields.py:85" in worked or "line 85" in worked
    assert "example.com" not in text and "placeholder" not in worked.lower()

    image = MEDIA / "worked-example.jpg"
    data = image.read_bytes()
    width, height = _jpeg_size(data)
    assert width >= 1400 and width > height
    provenance = json.loads((MEDIA / "worked-example.provenance.json").read_text())
    assert provenance["source_pr"] == "https://github.com/marshmallow-code/webargs/pull/832"
    assert provenance["head_sha"] == "be8461c20e8c74b3860c826af7927f966c9262d7"
    assert provenance["product"] == "Xplico"
    assert "xplico explain" in provenance["command"]
    assert "--infographic local" in provenance["command"]
    assert provenance["voice"] == "none"
    assert provenance["image_path"] == "docs/media/readme/worked-example.jpg"
    assert provenance["image_sha256"] == hashlib.sha256(data).hexdigest()
    assert len(provenance["capture_note"]) >= 40
    artifacts = provenance["artifacts"]
    assert set(artifacts) == {"video.mp4", "page.html", "infographic.png"}
    for name, info in artifacts.items():
        assert re.fullmatch(r"[0-9a-f]{64}", info["sha256"]), name
        assert info["bytes"] > 1000, name
        assert info["captured_in"] in {"worked-example.jpg", "artifacts only"}


def test_readme_headings_and_navigation_are_accessible() -> None:
    text = _readme()
    visible = _strip_details(text)
    headings = re.findall(r"^(#{1,6})\s+(.+)$", visible, re.M)
    assert headings and headings[0][0] == "#"
    assert sum(1 for level, _ in headings if level == "#") == 1
    titles = [title.strip() for _, title in headings]
    assert [
        t
        for t in titles
        if t.startswith(
            (
                "Install",
                "Quick start",
                "Worked example",
                "How it works",
                "What is checked",
                "Documentation",
            )
        )
    ] == [
        "Install",
        "Quick start",
        "Worked example: marshmallow-code/webargs#832",
        "How it works",
        "What is checked, what you judge",
        "Documentation",
    ]
    for phrase in ("click here", "read more", "learn more"):
        assert phrase not in visible.lower()
    assert visible.count("## Documentation") == 1
