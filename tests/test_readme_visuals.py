"""Visual-first README checks: hero, worked example, diagrams, and receipts."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

import pytest

from readme_links import RAW, HTMLTargets, require_readme_target

ROOT = Path(__file__).resolve().parents[1]
README_PATH = ROOT / "README.md"
MEDIA = ROOT / "docs" / "media" / "readme"
DEMO_URL = "https://github.com/komaksym/xplico/releases/latest/download/xplico-demo-12s.mp4"

PALETTE_BLOCK = (
    "- Dark canvas: #0D1117, elevated cards: #161B22, hairline borders: #30363D, crisp ink: #E6EDF3\n"
    "- Light canvas: #FFFFFF and #F6F8FB, borders: #D0D7DE, ink: #1F2328\n"
    "- Accents: blue #818CF8 / #4F46E5, teal #2DD4BF / #0D9488, "
    "amber #F5B942 / #C2410C, green #3FB950 / #1A7F37"
)
PALETTE_HEXES = (
    "#0D1117",
    "#161B22",
    "#30363D",
    "#E6EDF3",
    "#FFFFFF",
    "#F6F8FB",
    "#D0D7DE",
    "#1F2328",
)
EXPECTED_MEDIA = {
    "workflow-dark.jpg",
    "workflow-light.jpg",
    "workflow.html",
    "workflow.receipt.json",
    "verification-dark.jpg",
    "verification-light.jpg",
    "verification.html",
    "verification.receipt.json",
    "worked-example-dark.jpg",
    "worked-example-light.jpg",
    "worked-example.provenance.json",
}


def _readme() -> str:
    return README_PATH.read_text(encoding="utf-8")


def _normalized(text: str) -> str:
    return " ".join(text.replace("\\\n", " ").split())


def _strip_details(text: str) -> str:
    while True:
        updated = re.sub(r"<details\b[^>]*>.*?</details>", "", text, flags=re.S | re.I)
        if updated == text:
            return text
        text = updated


def _raw_section(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:] if end == -1 else text[start:end]


def _visible_section(text: str, heading: str) -> str:
    return _raw_section(_strip_details(text), heading)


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


def _ocr_text(path: Path) -> str:
    done = subprocess.run(
        ["tesseract", str(path), "stdout", "--psm", "11"],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return done.stdout.lower()


def test_readme_has_one_adaptive_hero_linked_to_demo() -> None:
    text = _readme()
    hero_start = text.index("<picture>")
    hero_end = text.index("</picture>") + len("</picture>")
    hero = text[hero_start:hero_end]
    assert f'<a href="{DEMO_URL}">' in text[max(0, hero_start - 160) : hero_start]
    dark = f"{RAW}docs/images/xplico-hero-dark.png"
    light = f"{RAW}docs/images/xplico-hero-light.png"
    assert f'srcset="{dark}"' in hero
    assert f'srcset="{light}"' in hero
    assert f'src="{light}"' in hero
    assert 'srcset="docs/' not in hero
    assert text.count("<picture>") == 4
    for url in (dark, light):
        local = require_readme_target(url, ROOT)
        assert local is not None and local.is_file(), url
    assert "demo-12s-preview" not in text
    assert not (MEDIA / "demo-12s-preview.jpg").exists()
    assert not (MEDIA / "demo-12s-preview.provenance.json").exists()
    assert text.count(DEMO_URL) == 2
    between = text[hero_end : text.index("## Install")]
    assert "<img" not in between
    assert "*Real output for" in between
    assert "Watch the 12-second demo" in between
    status = next(line for line in text.splitlines() if line.startswith("**Status:**"))
    assert "model API key" in status
    assert "no account, API key" not in status


def test_readme_media_targets_are_absolute_and_exist() -> None:
    text = _readme()
    assert "<style" not in text.lower() and "style=" not in text.lower()
    blocks = re.findall(r"<picture>.*?</picture>", text, flags=re.S)
    assert len(blocks) == 4
    for block in blocks:
        dark = re.search(r'<source media="\(prefers-color-scheme: dark\)" srcset="([^"]+)">', block)
        light = re.search(
            r'<source media="\(prefers-color-scheme: light\)" srcset="([^"]+)">', block
        )
        image = re.search(r'<img\b[^>]*\bsrc="([^"]+)"', block)
        assert dark and light and image, block
        assert dark.group(1) != light.group(1)
        for target, theme in ((dark.group(1), "dark"), (light.group(1), "light")):
            assert target.startswith(RAW), target
            relative = target.removeprefix(RAW)
            assert relative.startswith("docs/") and f"-{theme}." in relative, target
            local = require_readme_target(target, ROOT)
            assert local is not None and local.is_file(), target
        assert image.group(1) == light.group(1)
    parser = HTMLTargets()
    parser.feed(text)
    media_targets = [
        (tag, name, target) for tag, name, target in parser.targets if name in ("src", "srcset")
    ]
    assert len(media_targets) == 12
    for tag, name, target in parser.targets:
        if name in ("src", "srcset"):
            assert tag in {"img", "source"}, (tag, name, target)
            assert target.startswith(RAW), target
            local = require_readme_target(target, ROOT)
            assert local is not None and local.is_file(), target
        elif name == "href":
            require_readme_target(target, ROOT)
    for match in re.finditer(r"<img\b[^>]*>", text):
        tag = match.group(0)
        alt = re.search(r'alt="([^"]+)"', tag)
        assert alt and len(alt.group(1)) >= 24, tag


def test_readme_media_directory_has_no_stale_previews() -> None:
    assert {path.name for path in MEDIA.iterdir() if path.is_file()} == EXPECTED_MEDIA


def test_readme_keeps_core_content_visible_and_folds_advanced_details() -> None:
    text = _readme()
    visible = _strip_details(text)
    plain = _visible_plain_text(text)
    words = _word_tokens(plain)
    assert 250 <= len(words) <= 399, f"visible README word count {len(words)}"

    visible_prompt = re.search(r"```text\n(.*?)\n\s*```", visible, re.S)
    assert visible_prompt, "copyable agent prompt must stay visible"
    assert len(visible_prompt.group(1).split()) <= 55
    assert re.search(r"```sh\n", visible), "copyable shell commands must stay visible"
    install = _normalized(visible).replace("$REPO", "git+https://github.com/komaksym/xplico")
    assert (
        "uv tool install --python 3.12 --with-executables-from playwright "
        '"xplico[video] @ git+https://github.com/komaksym/xplico"'
    ) in install
    assert "playwright install chromium" in visible
    assert "xplico doctor" in visible
    assert "xplico explain --source fixture:shop" in _normalized(visible)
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
        "workflow": 24,
        "verification": 28,
    }
    for slug, budget in expected.items():
        image_rels = {theme: f"docs/media/readme/{slug}-{theme}.jpg" for theme in ("dark", "light")}
        image_urls = {theme: f"{RAW}{rel}" for theme, rel in image_rels.items()}
        for image_url in image_urls.values():
            assert image_url in text, image_url
            local = require_readme_target(image_url, ROOT)
            assert local is not None and local.is_file(), image_url
        image_bytes = {theme: (ROOT / rel).read_bytes() for theme, rel in image_rels.items()}
        assert image_bytes["dark"] != image_bytes["light"]
        for rel in image_rels.values():
            data = (ROOT / rel).read_bytes()
            assert _jpeg_size(data) == (1920, 1080)
            assert len(data) <= 220_000
        html_path = MEDIA / f"{slug}.html"
        receipt_path = MEDIA / f"{slug}.receipt.json"
        prompt_path = ROOT / "prompts" / f"readme-{slug}.md"
        for path in (html_path, receipt_path, prompt_path):
            assert path.is_file(), path

        receipt = json.loads(receipt_path.read_text())
        prompt = prompt_path.read_text()
        html = html_path.read_text()

        assert receipt["skill"] == "baoyu-infographic"
        assert receipt["backend"].startswith("agent-drawn-html-jpeg")
        assert receipt["style"] == "editorial-dark-light"
        assert receipt["layout"] == "bento-grid"
        assert receipt["aspect_ratio"] == "16:9"
        assert receipt["source"] == f"docs/media/readme/{slug}.html"
        assert receipt["prompt_path"] == f"prompts/readme-{slug}.md"
        assert receipt["image_paths"] == image_rels
        for theme in image_rels:
            assert receipt["image_sha256"][theme] == hashlib.sha256(image_bytes[theme]).hexdigest()
        assert (ROOT / receipt["source"]).is_file()
        assert len(receipt["purpose"]) >= 20
        assert len(receipt["visual_note"]) >= 20
        assert len(receipt["user_approval"]) >= 20
        assert "renderer" in receipt
        assert receipt["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()
        created = datetime.fromisoformat(receipt["created_at"])
        assert created.tzinfo is not None

        declared, words = _prompt_words(prompt)
        assert declared == len(words) == receipt["word_count"]
        assert 10 <= declared <= budget <= 30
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
        assert "craft-handmade" not in prompt.lower()
        assert "craft-handmade" not in html.lower()
        assert "#fff8f0" not in html.lower()
        assert "prefers-color-scheme: dark" in html
        assert re.search(r'<html[^>]*\blang="en"', html)
        assert re.search(r'<meta[^>]+name="viewport"', html)
        assert not re.search(r'\b(?:src|href)\s*=\s*["\']https?://', html)
        assert not re.search(r"@import|url\(\s*['\"]?https?://", html)
        assert "<script" not in html.lower()

    jpgs = sorted(MEDIA.glob("*.jpg"))
    assert len(jpgs) == 6
    assert all(path.stat().st_size <= 220_000 for path in jpgs)
    assert sum(path.stat().st_size for path in jpgs) <= 1_200_000


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is unavailable")
def test_readme_diagram_jpegs_contain_expected_text_via_ocr() -> None:
    for slug in ("workflow", "verification"):
        _, words = _prompt_words((ROOT / "prompts" / f"readme-{slug}.md").read_text())
        required = {
            token for token in (re.sub(r"[^a-z0-9]", "", word.lower()) for word in words) if token
        }
        for theme in ("dark", "light"):
            ocr_tokens = set(re.findall(r"[a-z0-9]+", _ocr_text(MEDIA / f"{slug}-{theme}.jpg")))
            assert not required - ocr_tokens, (slug, theme, sorted(required - ocr_tokens))
    worked_required = {
        "real",
        "xplico",
        "run",
        "marshmallow",
        "code",
        "webargs",
        "832",
        "page",
        "html",
        "scene",
        "infographic",
        "png",
        "video",
        "mp4",
        "11",
    }
    for theme in ("dark", "light"):
        ocr_tokens = set(re.findall(r"[a-z0-9]+", _ocr_text(MEDIA / f"worked-example-{theme}.jpg")))
        assert not worked_required - ocr_tokens, (theme, sorted(worked_required - ocr_tokens))


def test_readme_caption_intro_and_status_are_concise() -> None:
    text = _readme()
    visible = _strip_details(text)
    lines = [line.strip() for line in visible.splitlines() if line.strip()]
    caption = next(line for line in lines if line.startswith("*Real output"))
    intro = next(line for line in lines if line.startswith("Xplico turns"))
    status = next(line for line in lines if line.startswith("**Status:**"))
    assert len(_word_tokens(_visible_plain_text(caption))) <= 22
    assert len(_word_tokens(_visible_plain_text(intro))) <= 20
    assert intro.count(".") == 1
    assert len(_word_tokens(_visible_plain_text(status))) <= 22
    for repeated in ("video", "page", "infographic"):
        assert repeated not in status.lower()


def test_readme_install_commands_are_separate_and_choose_one() -> None:
    text = _readme()
    visible = _strip_details(text)
    install = _visible_section(text, "## Install")
    blocks = re.findall(r"```(?:sh)?\n(.*?)```", install, re.S)
    install_blocks = [block for block in blocks if "uv tool install" in block]
    codex_blocks = [block for block in blocks if "xplico skill install codex" in block]
    claude_blocks = [block for block in blocks if "xplico skill install claude" in block]
    assert len(install_blocks) == 1
    assert "playwright install chromium" in install_blocks[0]
    assert "xplico doctor" in install_blocks[0]
    assert "skill install" not in install_blocks[0]
    assert len(codex_blocks) == 1 and len(claude_blocks) == 1
    assert "skill install claude" not in codex_blocks[0]
    assert "skill install codex" not in claude_blocks[0]
    assert re.search(r"\b(?:choose|pick) one\b", install, re.I)
    assert 'xplico skill install codex --dest "$PWD"' in visible
    assert "xplico skill install claude --dest ~/.claude/skills" in visible
    assert 'REPO="git+https://github.com/komaksym/xplico"' in install_blocks[0]
    normalized_install = _normalized(install_blocks[0])
    assert (
        'uv tool install --python 3.12 --with-executables-from playwright "xplico[video] @ $REPO"'
    ) in normalized_install
    expanded = normalized_install.replace("$REPO", "git+https://github.com/komaksym/xplico")
    assert (
        "uv tool install --python 3.12 --with-executables-from playwright "
        '"xplico[video] @ git+https://github.com/komaksym/xplico"'
    ) in expanded
    assert (
        _normalized(visible).count(
            "uv tool install --python 3.12 --with-executables-from playwright "
            '"xplico[video] @ $REPO"'
        )
        == 1
    )
    assert "uv tool update-shell" in install
    assert "PATH" in install and "new terminal" in install
    assert "docs.astral.sh/uv/getting-started/installation/" in install
    smoke_blocks = [block for block in blocks if "fixture:shop" in block]
    assert len(smoke_blocks) == 1
    assert _normalized(smoke_blocks[0]) == (
        'xplico explain --source fixture:shop --voice none --out "$PWD/xplico-smoke"'
    )
    setup = _raw_section(text, "## Setup")
    assert "uv tool install" not in setup


def test_readme_visible_code_blocks_fit_phone_width() -> None:
    visible = _strip_details(_readme())
    blocks = re.findall(r"```[a-z]*\n(.*?)```", visible, re.S)
    assert blocks
    for block in blocks:
        longest = max(block.splitlines(), key=len)
        assert len(longest) <= 54, longest


def test_readme_worked_example_shows_code_and_full_size_link_and_folds_citations() -> None:
    text = _readme()
    worked_visible = _visible_section(text, "## Worked example")
    code_match = re.search(r"```(?:\w+)?\n(.*?)```", worked_visible, re.S)
    assert code_match, "worked example needs a short visible code block"
    code = code_match.group(1)
    for line in ("empty_value = 0", '"1,,3"', "[1, 0, 3]", "(1, 0, 3)"):
        assert line in code, line
    for label in ("setting", "input", "output"):
        assert label in code.lower(), label
    light_rel = "docs/media/readme/worked-example-light.jpg"
    dark_rel = "docs/media/readme/worked-example-dark.jpg"
    light = f"{RAW}{light_rel}"
    dark = f"{RAW}{dark_rel}"
    for url in (light, dark):
        local = require_readme_target(url, ROOT)
        assert local is not None and local.is_file(), url
    assert re.search(
        rf"<picture>\s*"
        rf'<source media="\(prefers-color-scheme: dark\)" srcset="{re.escape(dark)}">\s*'
        rf'<source media="\(prefers-color-scheme: light\)" srcset="{re.escape(light)}">\s*'
        rf'<img[^>]+src="{re.escape(light)}">\s*'
        rf"</picture>\s*"
        rf"Full size: \[Light\]\({re.escape(light)}\) · "
        rf"\[Dark\]\({re.escape(dark)}\)",
        worked_visible,
        re.S,
    ), "worked example needs adaptive picture and separate full-size Light and Dark links"
    assert f'<a href="{light}">' not in worked_visible
    assert f'<a href="{dark}">' not in worked_visible
    assert "Click to zoom" not in worked_visible
    assert "full size" in worked_visible.lower()
    assert "src/webargs/fields.py:85" not in worked_visible
    assert "tests/test_core.py:1119" not in worked_visible
    worked_raw = _raw_section(text, "## Worked example")
    assert "src/webargs/fields.py:85" in worked_raw
    assert "tests/test_core.py:1119" in worked_raw
    assert "<details>" in worked_raw and "<summary>" in worked_raw


def test_readme_judgment_explains_concrete_checker_misses() -> None:
    text = _readme()
    checked = _visible_section(text, "## What is checked, what you judge")
    lowered = checked.lower()
    assert len(_word_tokens(_visible_plain_text(checked))) <= 80
    assert "do not prove" in lowered or "does not prove" in lowered
    assert "wrong interpretation" in lowered or "wrong reading" in lowered
    assert "dynamic" in lowered and "arrow" in lowered
    assert "omissions" in lowered


def test_readme_spacy_wheel_install_stays_copyable_in_fenced_shell() -> None:
    text = _readme()
    narration = _raw_section(text, "## Optional narration")
    blocks = re.findall(r"```sh\n(.*?)```", narration, re.S)
    spacy_blocks = [block for block in blocks if "en-core-web-sm" in block]
    assert len(spacy_blocks) == 1
    block = spacy_blocks[0]
    assert 'MODEL="https://github.com/explosion/spacy-models"' in block
    assert 'MODEL="$MODEL/releases/download"' in block
    assert 'NAME="en_core_web_sm-3.8.0"' in block
    assert 'WHEEL="$MODEL/$NAME/$NAME-py3-none-any.whl"' in block
    normalized = _normalized(block)
    assert normalized.endswith(
        'uv pip install --python "$(uv tool dir)/xplico/bin/python" "en-core-web-sm @ $WHEEL"'
    )
    reconstructed = (
        "https://github.com/explosion/spacy-models"
        "/releases/download/en_core_web_sm-3.8.0"
        "/en_core_web_sm-3.8.0-py3-none-any.whl"
    )
    assert reconstructed.endswith("/en_core_web_sm-3.8.0-py3-none-any.whl")
    for line in block.splitlines():
        assert len(line) <= 54, line


def test_readme_uses_well_named_expandable_sections() -> None:
    text = _readme()
    summaries = re.findall(r"<summary>(.*?)</summary>", text, re.S)
    assert len(summaries) >= 5
    assert len(set(summaries)) == len(summaries)
    for summary in summaries:
        assert 2 <= len(summary.split()) <= 10, summary


def test_readme_worked_example_is_a_real_captured_run_with_provenance() -> None:
    text = _readme()
    worked = text[text.index("## Worked example") :]
    worked = worked[: worked.find("\n## ", 1)]
    assert "marshmallow-code/webargs#832" in worked
    assert "https://github.com/marshmallow-code/webargs/pull/832" in worked
    assert f"{RAW}docs/media/readme/worked-example-light.jpg" in worked
    assert f"{RAW}docs/media/readme/worked-example-dark.jpg" in worked
    assert "empty_value" in worked and '"1,,3"' in worked
    assert "[1, 0, 3]" in worked and "(1, 0, 3)" in worked
    assert "src/webargs/fields.py:85" in worked or "line 85" in worked
    assert "example.com" not in text and "placeholder" not in worked.lower()

    paths = {
        "dark": "docs/media/readme/worked-example-dark.jpg",
        "light": "docs/media/readme/worked-example-light.jpg",
    }
    provenance = json.loads((MEDIA / "worked-example.provenance.json").read_text())
    assert provenance["source_pr"] == "https://github.com/marshmallow-code/webargs/pull/832"
    assert provenance["head_sha"] == "be8461c20e8c74b3860c826af7927f966c9262d7"
    assert provenance["product"] == "Xplico"
    assert "xplico explain" in provenance["command"]
    assert "--infographic local" in provenance["command"]
    assert provenance["voice"] == "none"
    assert provenance["image_paths"] == paths
    for theme, rel in paths.items():
        data = (ROOT / rel).read_bytes()
        width, height = _jpeg_size(data)
        assert width >= 1400 and width > height
        assert len(data) <= 220_000
        assert provenance["image_sha256"][theme] == hashlib.sha256(data).hexdigest()
    assert len(provenance["capture_note"]) >= 40
    artifacts = provenance["artifacts"]
    assert set(artifacts) == {"video.mp4", "page.html", "infographic.png"}
    for name, info in artifacts.items():
        assert re.fullmatch(r"[0-9a-f]{64}", info["sha256"]), name
        assert info["bytes"] > 1000, name
        assert info["captured_in"] == "worked-example-dark.jpg and worked-example-light.jpg"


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
