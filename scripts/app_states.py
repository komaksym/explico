"""Run with uv run python scripts/app_states.py OUT [--capture] [--runs 5]."""

import argparse
import base64
import json
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter

from playwright.sync_api import Error, Page, sync_playwright

from prc.explainer.check import verify_board
from prc.explainer.page import render_page
from prc.explainer.render import fill, join_gate
from prc.explainer.review import review as review_board
from prc.explainer.timing import check_stamped_cues, fit_sentences
from prc.explainer.voice import NoneBackend
from prc.presentation import review_graphic

DATA = Path(__file__).resolve().parents[1] / "tests/data"
LOOKS = ("sorting", "paper")
SCROLL_TARGETS = {"basic": ["Change surface"]}

# Name, control to activate with Enter, visible result, expected text.
WALK = [
    ("Title", "", "#scale", "show date added"),
    ("Change map", "#next", "#scale", "Prospect row"),
    ("Map source", "#scale .pg-hit", "#panel-title", "e2e_invitation_shortlist.py line 652"),
    ("Unknown dates", "#next", "#scale", "invalid_timestamp"),
    ("Changed code", "#next", "#scale", "if len(matches) != 1"),
    ("Source hunk", "#scale .pg-hit", "#panel-title", "invitation_shortlist.py line 453"),
    ("Test cases", "#next", "#scale", "Invalid values stay unknown"),
    ("Summary", "#next", "#scale", "Unknown stays unknown"),
    ("Infographic", "#info-open", "#info[open]", "Close"),
    ("Coverage gaps", "#not-covered summary", "#not-covered[open] li", "88 lines"),
    ("Priority excerpt", ".pr-code summary", ".pr-code[open]", "len(matches)"),
]
REVIEW = [
    ("Overview", "", ".banner", "FIXTURE DATA"),
    ("Change surface", "", "table", "mapped and falsification-closed"),
    ("Agent trace", "summary", "details[open] p", "Read src/app.py"),
    ("Evidence", "summary:text-is('diff:src/app.py')", "details[open] pre", "HTTP client wrapper"),
]
FAILURES = [
    ("Missing check", "", ".st-uncertainty", "required result missing"),
]


def generate(out: Path) -> dict[str, Path]:
    board = json.loads((DATA / "explainer/boards/mdp12.json").read_text())
    source = json.loads((DATA / "explainer/maps/pr12.json").read_text())
    fill(board, source, verify_board(board, source))
    join_gate(board, source, out)
    duration, _ = fit_sentences(board, NoneBackend(), out, [])
    problems = check_stamped_cues(board)
    if problems:
        raise ValueError(problems)
    pages = {}
    brief = review_graphic.brief(source, board, review_board(board, source))
    assert brief.title == "Each row now shows its date added."
    graphic = out / "date-added.png"
    review_graphic.draw(brief, graphic)
    for look in LOOKS:
        render_page(
            board,
            source,
            out / look,
            duration,
            False,
            infographic=graphic.read_bytes(),
            look_name=look,
        )
        pages[look] = out / look / "page.html"

    player = out / "playback"
    player.mkdir(exist_ok=True)
    with wave.open(str(player / "narration.wav"), "wb") as audio:
        audio.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x80" * round(duration * 8000))
    reading = [
        {
            "units": ["src/linkedin_mdp_mcp/invitation_shortlist.py::_date_added"],
            "say": "How the report finds the date added.",
        }
    ]
    render_page(dict(board, reading=reading), source, player, duration, True)
    pages["playback"] = player / "page.html"

    # Fault injection at the renderer boundary after checking the intact board.
    for file in source["files"]:
        if file["path"] == "tests/e2e_invitation_shortlist.py":
            file["hunks"] = []
    render_page(board, source, out / "damaged", duration, True)
    pages["damaged"] = out / "damaged/page.html"
    return pages


def review(out: Path, case: str) -> Path:
    result = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "prc.cli",
            "review",
            "--source",
            f"fixture:{case}",
            "--store",
            str(out / case / "store"),
            "--out",
            str(out / case / "reviews"),
        ]
    )
    return Path(json.loads(result)["out_dir"]) / "index.html"


def playback(page: Page, shots: Path | None) -> list[str]:
    states = []

    def capture(name: str, position: str = "") -> None:
        states.append(name)
        if shots:
            if position:
                audio.evaluate(f"a => a.currentTime = {position}")
                page.wait_for_function("!narr.seeking && !narr.paused")
            if name != "Reading fold":
                page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
            page.screenshot(path=shots / "playback" / (name + ".png"))

    play = page.locator("#play")
    audio = page.locator("#narr")
    assert (audio.get_attribute("src") or "").startswith("data:audio/wav;base64,")
    play.press("Enter")
    page.wait_for_function("!narr.paused && narr.currentTime > 0.1")
    assert play.inner_text() == "Pause"
    capture("Play", "2")
    play.press("Enter")
    assert audio.evaluate("a => a.paused") and play.inner_text() == "Play"
    paused = audio.evaluate("a => a.currentTime")
    capture("Pause")
    assert audio.evaluate("a => a.currentTime") == paused
    play.press("Enter")
    assert audio.evaluate("a => a.currentTime") >= paused
    page.wait_for_function("t => !narr.paused && narr.currentTime > t + 0.2", arg=paused)
    assert play.inner_text() == "Pause"
    capture("Resume", "6")
    audio.evaluate("a => a.currentTime = PRC.board.scenes[0].end - 0.2")
    page.wait_for_function("counter.textContent === 'Scene 2 of 6' && !narr.paused")
    page.wait_for_function("document.querySelector('#scale').innerText.includes('Prospect row')")
    capture("Auto-advance", "PRC.board.scenes[1].end - 2")
    play.press("Enter")
    page.locator("#strip button").last.press("Enter")
    page.wait_for_function("!document.querySelector('.pg-ghost')")
    play.press("Enter")
    audio.evaluate("a => a.currentTime = a.duration - 0.2")
    page.wait_for_function("narr.ended && document.querySelector('#play').textContent === 'Play'")
    play.press("Enter")
    page.wait_for_function("""() => {
        const start = PRC.board.scenes.at(-1).start;
        return !narr.paused && narr.currentTime > start && narr.currentTime < start + 2;
    }""")
    assert play.inner_text() == "Pause"
    capture("Replay", "narr.duration - 2")
    play.press("Enter")
    page.wait_for_function("narr.paused && document.querySelector('#play').textContent === 'Play'")
    page.locator("#prev").press("Enter")
    assert page.locator(".pg-ghost").count() == 1
    page.wait_for_function("""!document.querySelector('.pg-ghost') &&
        getComputedStyle(document.querySelector('#scale')).opacity === '1'""")
    assert page.locator("#counter").inner_text() == "Scene 5 of 6"
    page.get_by_text("Invalid values stay unknown", exact=False).first.wait_for()
    capture("Normal motion")
    page.locator("#reading summary").first.press("Enter")
    fold = page.locator("#reading details[open]")
    assert "len(matches)" in fold.inner_text() and fold.locator("span.t-k").first.is_visible()
    fold.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
    capture("Reading fold")
    return states


def exercise(page: Page, case: str, path: Path, shots: Path | None) -> list[str]:
    page.emulate_media(reduced_motion="no-preference" if case == "playback" else "reduce")
    page.goto(path.as_uri())
    if case == "playback":
        return playback(page, shots)
    states = WALK
    if case == "basic":
        states = REVIEW
    elif case == "hostile":
        states = FAILURES
    elif case == "damaged":
        page.locator("#play").press("Enter")
        page.wait_for_function("document.querySelector('audio').error !== null")
        assert page.locator("#play").inner_text() == "Play"
        page.keyboard.press("ArrowRight")
        states = [("Missing hunk", "#scale .pg-hit", "#panel", "No local diff for this line.")]
    else:
        assert page.locator("#prev").is_disabled() and page.locator("#play").is_disabled()
        assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
        for key in ("ArrowRight", "ArrowRight", "ArrowLeft"):
            page.keyboard.press(key)
        assert page.locator("#counter").inner_text() == "Scene 2 of 6"
        assert not page.locator("#stage .pg-ghost").count()
        page.locator("#prev").press("Enter")
        assert page.locator("#counter").inner_text() == "Scene 1 of 6"
    for name, control, selector, text in states:
        if control:
            page.locator(control).first.press("Enter")
        target = page.locator(selector).first
        assert target.is_visible() and text.casefold() in target.inner_text().casefold(), (
            case,
            name,
            text,
            target.inner_text()[:250],
        )
        if name == "Summary":
            assert page.locator("#next").is_disabled()
        if name == "Infographic":
            page.keyboard.press("ArrowLeft")
            assert page.locator("#counter").inner_text() == "Scene 6 of 6"
            assert page.locator("#info img").evaluate(
                "img => img.decode().then(() => img.naturalWidth)"
            )
            png = (path.parent.parent / "date-added.png").read_bytes()
            assert page.locator("#info img").evaluate("img => img.currentSrc") == (
                "data:image/png;base64," + base64.b64encode(png).decode()
            )
        if name in ("Source hunk", "Map source", "Missing hunk"):
            line = "453" if name == "Source hunk" else "652"
            assert (page.locator("#panel-gh").get_attribute("href") or "").endswith("#L" + line)
            if name != "Missing hunk":
                assert page.locator("#panel-diff .hk-hit").is_visible()
        if name == "Priority excerpt":
            assert target.locator("span.t-k").first.is_visible()
        if name == "Missing check":
            assert "src/<script>alert(1)</script>.py" in page.locator("table").inner_text()
            assert not page.locator("script, [onmouseover]").count()
        if shots or name in SCROLL_TARGETS.get(case, []):
            target.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
        if shots:
            page.screenshot(path=shots / case / (name + ".png"))
        if name in ("Map source", "Source hunk", "Infographic"):
            page.keyboard.press("Escape")
            assert not target.is_visible()
            assert page.locator(control).first.evaluate("el => el === document.activeElement")
    return [row[0] for row in states if row[0] not in SCROLL_TARGETS.get(case, [])]


def sheet(page: Page, out: Path, states: dict[str, list[str]]) -> None:
    tiles = [
        [f"{case} / {name}", base64.b64encode((out / case / (name + ".png")).read_bytes()).decode()]
        for case, names in states.items()
        for name in names + SCROLL_TARGETS.get(case, [])
    ]
    data = page.evaluate(
        """async tiles => {
        const canvas = document.createElement('canvas');
        canvas.width = 4 * 408;
        canvas.height = Math.ceil(tiles.length / 4) * 288;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#20232a';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = 'white';
        ctx.font = 'bold 16px system-ui';
        await Promise.all(tiles.map(async ([name, png], i) => {
            const image = new Image();
            image.src = 'data:image/png;base64,' + png;
            await image.decode();
            const x = 4 + i % 4 * 408, y = Math.floor(i / 4) * 288;
            ctx.fillText(name, x, y + 22);
            ctx.drawImage(image, x, y + 30, 400, 250);
        }));
        return canvas.toDataURL('image/jpeg', 0.94).split(',')[1];
    }""",
        tiles,
    )
    (out / "sheet.jpg").write_bytes(base64.b64decode(data))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    if args.runs < 1 or not __debug__:
        parser.error("require positive runs and enabled assertions")
    start = perf_counter()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    times = []
    with ThreadPoolExecutor(max_workers=3) as pool, ExitStack() as stack:
        walkthrough = pool.submit(generate, out)
        reviews = {case: pool.submit(review, out, case) for case in ("basic", "hostile")}
        driver = stack.enter_context(sync_playwright())
        browser = driver.chromium.launch(headless=True, args=["--mute-audio"])
        pages = walkthrough.result()
        pages.update({case: job.result() for case, job in reviews.items()})
        ready = perf_counter()
        errors: list[Error] = []
        for _ in range(args.runs):
            before = perf_counter()
            page = browser.new_page(
                viewport={"width": 1280, "height": 800}, reduced_motion="reduce"
            )
            page.set_default_timeout(3000)
            page.on("pageerror", lambda error: errors.append(error))
            states = {
                case: exercise(page, case, path, out if args.capture else None)
                for case, path in pages.items()
            }
            if args.capture:
                page.goto("about:blank")
                sheet(page, out, states)
            page.close()
            assert not errors, errors
            times.append(perf_counter() - before)
        browser.close()
    report = dict(
        states=states,
        scroll_targets=SCROLL_TARGETS,
        capture=args.capture,
        setup_s=ready - start,
        passes_s=times,
        total_s=perf_counter() - start,
    )
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
