"""Run with uv run python scripts/app_states.py OUT [--capture] [--runs 5]."""

import argparse
import base64
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter

from playwright.sync_api import Error, Page, sync_playwright

from prc.explainer.check import verify_board
from prc.explainer.page import render_page
from prc.explainer.render import fill, join_gate
from prc.explainer.timing import check_stamped_cues, fit_sentences
from prc.explainer.voice import NoneBackend

DATA = Path(__file__).resolve().parents[1] / "tests/data"
LOOKS = ("sorting", "paper")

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
    for look in LOOKS:
        render_page(
            board,
            source,
            out / look,
            duration,
            False,
            infographic=(DATA / "infographic/shop-brief.png").read_bytes(),
            look_name=look,
        )
        pages[look] = out / look / "page.html"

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


def exercise(page: Page, case: str, path: Path, shots: Path | None) -> list[str]:
    page.goto(path.as_uri())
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
        if shots:
            target.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
            page.screenshot(path=shots / case / (name + ".png"))
        if name in ("Map source", "Source hunk", "Infographic"):
            page.keyboard.press("Escape")
            assert not target.is_visible()
            assert page.locator(control).first.evaluate("el => el === document.activeElement")
    return [row[0] for row in states]


def sheet(page: Page, out: Path, states: dict[str, list[str]]) -> None:
    tiles = [
        [f"{case} / {name}", base64.b64encode((out / case / (name + ".png")).read_bytes()).decode()]
        for case, names in states.items()
        for name in names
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
        capture=args.capture,
        setup_s=ready - start,
        passes_s=times,
        total_s=perf_counter() - start,
    )
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
