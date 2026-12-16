#!/usr/bin/env python3
"""Drive the clickable page.html like a reviewer, in an isolated headless browser.

The page directory is served over local HTTP and driven with the agent-browser
CLI. Each state gets one screenshot: every scene via the strip, one hunk panel
per code scene, narration playing, auto-advance at a scene end, the infographic
dialog and the opened Not covered toggle. The run also checks Previous and
Next, arrow keys and space, the Open on GitHub URL against sha256(path), and
the absence of CI or file-count summaries. It fails when a step breaks, the
page logs an error, or two screenshots are byte-identical. Writes report.json.
Exit 0 PASS, 1 FAIL.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import functools
import glob
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from explico.presentation.urlpolicy import github_blob_url

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "artifacts/v3-proof/pr22"
GITHUB = re.compile(r"^https://github\.com/[^/]+/[^/]+/blob/[0-9a-f]{40}/\S+#L\d+$")
VISIBLE_ROWS = (
    "Array.prototype.filter.call(document.querySelectorAll('#scale .drow:not(.gap), #scale .item'),"
    " function (e) { return parseFloat(getComputedStyle(e).opacity) > 0.5; }).length"
)
CODE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".rs",
    ".go",
    ".cu",
    ".c",
    ".h",
    ".cpp",
    ".java",
    ".rb",
    ".sh",
}
HIGHLIGHT_SECTIONS = ("priorities", "reading")
_PATH_RE = re.compile(
    r"([^\s'\"<>]+?\.(?:tsx|jsx|cpp|java|py|js|ts|rs|go|cu|rb|sh|c|h))(?::\d+)?\b"
)
_CITE_PATH_RE = re.compile(r"(?:^|[\s(>])([A-Za-z0-9_./-]+):\d+\b")
_BLOB_HREF_RE = re.compile(r"^https://github\.com/[^/]+/[^/]+/blob/[0-9a-f]{40}/([^#?]+)")
_SCOPE_TAGS = frozenset({"section", "article", "li"})


def check_coverage(
    board: dict[str, Any],
    captured: dict[str, Any],
    tag: str,
    summary: str,
    items: int,
    links: list[list[str]],
) -> None:
    from explico.explainer.check import shown_files
    from explico.explainer.page import _refs, files_url
    from explico.explainer.units import units

    reading = board.get("reading")
    if isinstance(reading, list):
        listed = {x for e in reading if isinstance(e, dict) for x in e.get("units", [])}
        if all(u["id"] in listed for u in units(captured)):
            if tag != "P" or summary != "Every changed unit has an entry in the reading path.":
                raise Fail(f"Reading coverage wrong: {summary!r}")
            return
    if any(s["type"] == "diff" for s in board["scenes"]):
        if tag == "P" and summary == "Everything changed is on screen." and not links:
            return
        if tag != "DETAILS" or not re.fullmatch(r"Not covered: \d+ of \d+ changed lines", summary):
            raise Fail(f"Not covered summary wrong: {summary!r}")
        if items > 8 or any("#L" in href for _, href in links):
            raise Fail(f"Not covered lists {items} items or contains line links")
        return

    changed = [f["path"] for f in captured["files"] if "path" in f]
    cited = shown_files(board)
    for scene in board["scenes"]:
        if scene["type"] == "groups":
            cited.update(ref[0] for ref in _refs(scene))
    owner, number = captured["pr"].split("#")
    expected = [[p, files_url(owner, number, p)] for p in changed if p not in cited]
    text = (
        f"System view: no code lines on screen. Scenes cite {len(changed) - len(expected)} "
        f"of {len(changed)} changed files."
    )
    if tag != ("DETAILS" if expected else "P") or summary != text:
        raise Fail(f"System view coverage wrong: {summary!r}, expected {text!r}")
    if items != len(expected) or links != expected:
        raise Fail(f"Uncited file links wrong: {links!r}, expected {expected!r}")


def is_pure_system_view(scenes: Any) -> bool:
    """True when a board has zero `diff` scenes and zero `list` scenes."""
    return isinstance(scenes, list) and not any(
        isinstance(scene, dict) and scene.get("type") in {"diff", "list"} for scene in scenes
    )


def bare_number_legend_failure(labels: list[str], legend: str) -> str | None:
    """Fail when numbered stage controls carry no visible legend explaining them."""
    digits = [label.strip() for label in labels if label.strip().isdigit()]
    if digits and "number" not in legend.lower():
        joined = ", ".join(digits)
        return (
            f"#stage controls {joined} are bare numbers with no visible legend "
            "explaining them; #hint must explain the numbered controls "
            "(for example 'Select a number to see its source lines.')"
        )
    return None


class _HighlightParser(HTMLParser):
    """Collect unhighlighted code-file excerpts in #priorities and #reading."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.section_stack: list[str | None] = []
        self.current_file: str | None = None
        self._in_rd_path = False
        self._rd_path_buf: list[str] = []
        self.failures: list[str] = []
        self.tables: list[dict[str, Any] | None] = []

    def _section(self) -> str | None:
        for section in reversed(self.section_stack):
            if section in HIGHLIGHT_SECTIONS:
                return section
        return None

    def _table(self) -> dict[str, Any] | None:
        for table in reversed(self.tables):
            if table is not None:
                return table
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if tag == "section":
            self.section_stack.append(attr.get("id"))
        if tag in _SCOPE_TAGS and self._table() is None:
            self.current_file = None
            if tag == "li":
                unit = (attr.get("data-unit") or "").strip()
                if unit:
                    self.current_file = unit.split("::", 1)[0].strip() or None
        elif tag == "a" and self._table() is None and self._section() in HIGHLIGHT_SECTIONS:
            href = attr.get("href") or ""
            blob_match = _BLOB_HREF_RE.match(href)
            if blob_match is not None:
                self.current_file = blob_match.group(1)
            if "rd-p" in classes:
                self._in_rd_path = True
                self._rd_path_buf = []
        elif tag == "table":
            if "hk" in classes:
                self.tables.append(
                    {
                        "section": self._section(),
                        "file": self.current_file,
                        "rows": 0,
                        "tokens": 0,
                        "row_open": False,
                        "row_counts": False,
                        "row_text": [],
                        "in_cell": False,
                    }
                )
            else:
                self.tables.append(None)
        table = self._table()
        if table is None:
            return
        if tag == "tr":
            table["row_open"] = True
            table["row_counts"] = False
            table["row_text"] = []
            table["in_cell"] = False
            table["row_gap"] = "hk-gap" in classes
        elif tag == "td" and "hk-t" in classes:
            table["in_cell"] = True
            table["row_counts"] = True
        elif tag == "span" and any(cls.startswith("t-") for cls in classes):
            table["tokens"] += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "section":
            if self.section_stack:
                self.section_stack.pop()
            if self._table() is None:
                self.current_file = None
            return
        if tag in _SCOPE_TAGS and self._table() is None:
            self.current_file = None
            return
        if tag == "a" and self._in_rd_path:
            text = "".join(self._rd_path_buf).strip()
            self._in_rd_path = False
            self._rd_path_buf = []
            if text:
                self.current_file = re.sub(r":\d+$", "", text)
            return
        table = self._table()
        if tag == "table":
            if self.tables:
                finished = self.tables.pop()
                if finished is not None and finished["section"] in HIGHLIGHT_SECTIONS:
                    path = finished["file"]
                    if (
                        path is not None
                        and Path(path).suffix.lower() in CODE_EXTENSIONS
                        and finished["rows"] >= 3
                        and finished["tokens"] == 0
                    ):
                        self.failures.append(
                            f"{path} in #{finished['section']}: "
                            f"{finished['rows']} code lines with no syntax highlighting "
                            '(zero span[class^="t-"] tokens)'
                        )
            return
        if table is None:
            return
        if tag == "td":
            table["in_cell"] = False
        elif tag == "tr" and table["row_open"]:
            if (
                table["row_counts"]
                and not table.get("row_gap", False)
                and "".join(table["row_text"]).strip()
            ):
                table["rows"] += 1
            table["row_open"] = False
            table["row_counts"] = False
            table["row_text"] = []
            table["in_cell"] = False

    def handle_data(self, data: str) -> None:
        table = self._table()
        if table is not None:
            if table["in_cell"]:
                table["row_text"].append(data)
            return
        if self._in_rd_path:
            self._rd_path_buf.append(data)
            return
        if self._section() in HIGHLIGHT_SECTIONS:
            cite_match = _CITE_PATH_RE.search(data)
            if cite_match is not None and not cite_match.group(1).startswith("//"):
                self.current_file = cite_match.group(1)
                return
            match = _PATH_RE.search(data)
            if match is not None:
                self.current_file = match.group(1)


def unhighlighted_code_excerpts(html_text: str) -> list[str]:
    """Name each code-file excerpt in #priorities/#reading with no syntax tokens."""
    parser = _HighlightParser()
    parser.feed(html_text)
    parser.close()
    return parser.failures


class Fail(Exception):
    pass


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def end_headers(self) -> None:
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def send_head(self) -> Any:
        wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        path = Path(self.translate_path(self.path))
        if not wanted or not path.is_file() or not wanted.group(1) + wanted.group(2):
            return super().send_head()
        content = path.read_bytes()
        size = len(content)
        if wanted.group(1):
            first = int(wanted.group(1))
            last = min(int(wanted.group(2) or size - 1), size - 1)
        else:
            first, last = max(size - int(wanted.group(2)), 0), size - 1
        if first >= size or first > last:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        chunk = content[first : last + 1]
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Length", str(len(chunk)))
        self.end_headers()
        return io.BytesIO(chunk)


def browser_env() -> dict[str, str]:
    env = dict(os.environ)
    cache = env.get("PLAYWRIGHT_BROWSERS_PATH")
    if cache and "AGENT_BROWSER_EXECUTABLE_PATH" not in env:
        found = sorted(glob.glob(cache + "/chromium-*/chrome-mac*/*.app/Contents/MacOS/*"))
        if found:
            env["AGENT_BROWSER_EXECUTABLE_PATH"] = found[-1]
    return env


class Browser:
    def __init__(self, session: str, env: dict[str, str]) -> None:
        self.session, self.env = session, env

    def run(self, *args: str) -> str:
        done = subprocess.run(
            ["agent-browser", "--session", self.session, *args],
            capture_output=True,
            text=True,
            env=self.env,
        )
        if done.returncode != 0:
            raise Fail("agent-browser " + " ".join(args) + ": " + done.stderr.strip()[:300])
        return done.stdout.strip()

    def js(self, expr: str) -> Any:
        wrapped = "JSON.stringify((function () { return " + expr + "; })())"
        out = self.run("eval", "-b", base64.b64encode(wrapped.encode()).decode())
        value = json.loads(out)
        return json.loads(value) if isinstance(value, str) else value

    def until(self, expr: str, what: str) -> None:
        try:
            self.run("wait", "--fn", expr)
        except Fail as error:
            now = self.js("document.getElementById('counter').textContent")
            raise Fail(f"timed out waiting for {what} (page at {now!r})") from error

    def click_box(self, selector: str) -> None:
        self.run("scrollintoview", selector)
        box = self.js(
            "(function () { var r = document.querySelector("
            + json.dumps(selector)
            + ").getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()"
        )
        self.run("mouse", "move", str(round(box[0])), str(round(box[1])))
        self.run("mouse", "down")
        self.run("mouse", "up")


def main() -> int:
    arg = argparse.ArgumentParser()
    arg.add_argument(
        "--page", default=str(PROOF / "komaksym-linkedin-automation-22-05d2b71b8690/page.html")
    )
    arg.add_argument("--shots", default=str(PROOF / "browser"))
    opts = arg.parse_args()
    page, shots = Path(opts.page), Path(opts.shots)
    if not page.is_file():
        print("FAIL: page not found: " + str(page))
        return 1
    shots.mkdir(parents=True, exist_ok=True)
    taken: dict[str, str] = {}
    checks: list[str] = []
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(page.parent))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.socket.getsockname()[1]}/{page.name}"
    raw = subprocess.run(
        [
            "agent-browser",
            "session",
            "id",
            "--scope",
            "worktree",
            "--prefix",
            f"verifypage-{os.getpid()}",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not raw:
        print("FAIL: no isolated session")
        return 1
    b = Browser(raw.split()[-1], browser_env())

    def shot(name: str) -> None:
        path = shots / (name + ".png")
        b.run("screenshot", str(path))
        if not path.is_file() or path.stat().st_size == 0:
            raise Fail("screenshot " + name + " missing")
        taken[name] = hashlib.sha256(path.read_bytes()).hexdigest()

    def at_scene(n: int) -> None:
        b.until(
            f"document.getElementById('counter').textContent.indexOf('Scene {n} of') === 0",
            f"scene {n}",
        )

    def goto(i: int) -> None:
        b.run("click", f"#strip button:nth-child({i + 1})")
        at_scene(i + 1)

    def body_focus() -> None:
        b.js("(document.activeElement && document.activeElement.blur(), true)")

    def row_count(s: dict[str, Any]) -> int:
        if s["type"] == "diff":
            return len([r for r in s["rows"] if not r.get("gap") and "text" in r])
        return len(s["items"])

    try:
        b.run("set", "viewport", "1440", "900")
        b.run("open", url)
        b.until("window.explicoPage !== undefined", "page script")
        board = b.js("window.EXPLICO.board")
        targets = b.js("window.EXPLICO.targets")
        scenes = board["scenes"]
        captured = json.loads((page.parent / "map.json").read_text())
        owner = captured["pr"].split("#")[0]
        if len(scenes) < 2:
            raise Fail(f"only {len(scenes)} scene(s)")
        text = b.js("document.body.innerText")
        for banned in (r"\bno CI\b", r"\bCI (passed|failed|pending)\b", r"\b\d+ files\b", r"card"):
            if re.search(banned, text, re.I):
                raise Fail("page shows a banned summary matching " + banned)
        checks.append("no CI, file-count or card text in the page")

        highlight_failures = unhighlighted_code_excerpts(
            page.read_text(encoding="utf-8", errors="replace")
        )
        if highlight_failures:
            raise Fail("unhighlighted code excerpt(s): " + "; ".join(highlight_failures))
        checks.append("code excerpts in #priorities and #reading carry syntax highlighting")

        for i in range(len(scenes)):
            goto(i)
            if (
                b.js(
                    "document.querySelector('#strip button.on') === "
                    f"document.querySelector('#strip button:nth-child({i + 1})')"
                )
                is not True
            ):
                raise Fail(f"strip does not mark scene {i + 1}")
            shot(f"scene-{i}")
        checks.append(f"strip reaches all {len(scenes)} scenes")

        b.run("click", "#prev")
        at_scene(len(scenes) - 1)
        b.run("click", "#next")
        at_scene(len(scenes))
        if b.js("document.getElementById('next').disabled") is not True:
            raise Fail("Next stays enabled on the last scene")
        goto(0)
        body_focus()
        b.run("press", "ArrowRight")
        at_scene(2)
        b.run("press", "ArrowLeft")
        at_scene(1)
        checks.append("Previous, Next, ArrowLeft and ArrowRight move one scene")

        code = [i for i, t in enumerate(targets) if t]
        if not code and not is_pure_system_view(scenes):
            raise Fail("no code scene to click")
        if not code:
            checks.append(
                "pure System View board has no clickable code scene; "
                "hunk-panel check not applicable"
            )
        sample = ""
        for i in code:
            goto(i)
            controls = b.js(
                "(function () { var labels = Array.prototype.map.call("
                "document.querySelectorAll('#stage .pg-hit'),"
                " function (e) { return e.textContent.trim(); });"
                " var hint = document.getElementById('hint');"
                " return {labels: labels, legend: hint ? hint.textContent : ''}; })()"
            )
            legend_failure = bare_number_legend_failure(
                controls.get("labels") or [], controls.get("legend") or ""
            )
            if legend_failure is not None:
                raise Fail(f"scene {i + 1}: {legend_failure}")
            regions = b.js("document.querySelectorAll('#scale .pg-hit').length")
            if regions != len(targets[i]):
                raise Fail(
                    f"scene {i + 1}: {regions} clickable regions for {len(targets[i])} targets"
                )
            k = len(targets[i]) // 2
            b.click_box(
                "#scale .pg-hit[aria-label="
                + json.dumps("Open hunk for " + targets[i][k]["label"])
                + "]"
            )
            b.until("!document.getElementById('panel').hidden", f"hunk panel on scene {i + 1}")
            s = scenes[i]
            if s["type"] == "diff":
                rows = [r for r in s["rows"] if not r.get("gap") and "text" in r]
                path, line, removed = s["file"], rows[k]["num"], rows[k]["op"] == "-"
            else:
                if s["type"] == "groups":
                    cites = [it["line"] for g in s["groups"] for it in g["items"] if "line" in it]
                else:
                    cites = [it["cite"] for it in s["items"]]
                path, n = cites[k].rsplit(":", 1)
                line, removed = abs(int(n)), int(n) < 0
            sha = captured["base_sha"] if removed else captured["head_sha"]
            want = f"{github_blob_url(owner, sha, path)}#L{line}"
            href = b.js("document.getElementById('panel-gh').href")
            if href != want or not GITHUB.match(href):
                raise Fail(f"scene {i + 1} GitHub URL {href}, expected {want}")
            if b.js("document.querySelectorAll('#panel-diff tr.hk-hit').length") != 1:
                raise Fail(f"scene {i + 1} hunk does not mark the clicked line")
            if b.js("document.getElementById('panel').getBoundingClientRect().width") < 280:
                raise Fail(f"scene {i + 1} panel too narrow")
            sample = sample or href
            shot(f"scene-{i}-hunk")
            b.run("click", "#panel-close")
            b.until("document.getElementById('panel').hidden", "panel close")
        if code:
            checks.append(f"hunk panel and GitHub URL on {len(code)} code scene(s)")
            groups = [i for i in code if scenes[i]["type"] == "groups"]
            if groups:
                checks.append(
                    f"inspected {len(groups)} groups scene(s) on #stage; "
                    "bare-number controls carry a visible legend"
                )

        # The reveal check counts diff rows and list items; group boxes have neither.
        first = next((i for i in code if scenes[i]["type"] != "groups"), None)
        if first is None and is_pure_system_view(scenes):
            checks.append(
                "pure System View board (no diff or list scene); "
                "code-reveal pause check not applicable"
            )
        elif first is None:
            raise Fail("no diff or list scene to test the code reveal")
        else:
            goto(first)
            start = scenes[first]["start"]
            b.run("click", "#play")
            b.until(
                f"document.getElementById('narr').currentTime > {start}",
                "narration on the code scene",
            )
            b.run("click", "#play")
            b.until("document.getElementById('narr').paused", "pause on the code scene")
            offset = b.js("document.getElementById('narr').currentTime") - start
            if offset > 0.6:
                raise Fail(
                    f"pause landed {offset:.2f} s into scene {first + 1}; "
                    "too late to test the reveal"
                )
            visible, want_rows = b.js(VISIBLE_ROWS), row_count(scenes[first])
            if visible != want_rows:
                raise Fail(
                    f"paused {offset:.2f} s into scene {first + 1}: "
                    f"{visible} of {want_rows} code rows visible"
                )
            shot("paused-code")
            checks.append(
                f"pause {offset:.2f} s into scene {first + 1} shows all {want_rows} code rows"
            )

        goto(0)
        b.run("click", "#play")
        b.until("document.getElementById('narr').currentTime > 0.3", "narration to start")
        t0 = b.js("document.getElementById('narr').currentTime")
        b.run("wait", "1200")
        t1 = b.js("document.getElementById('narr').currentTime")
        if not t1 > t0 or b.js("document.getElementById('play').textContent") != "Pause":
            raise Fail(f"Play did not advance the narration ({t0:.2f} -> {t1:.2f})")
        shot("playing")
        b.run("click", "#play")
        b.until("document.getElementById('narr').paused", "Pause")
        checks.append(f"Play advances narration {t0:.2f} -> {t1:.2f} s; Pause stops it")

        body_focus()
        b.run("press", "Space")
        b.until("!document.getElementById('narr').paused", "space to play")
        b.run("press", "Space")
        b.until("document.getElementById('narr').paused", "space to pause")
        checks.append("space toggles narration")

        end = scenes[0]["end"]
        b.js(f"(document.getElementById('narr').currentTime = {end - 0.6}, true)")
        b.run("click", "#play")
        at_scene(2)
        b.run("wait", "400")
        shot("auto-advanced")
        b.run("click", "#play")
        b.until("document.getElementById('narr').paused", "pause after auto-advance")
        checks.append("narration crossing a scene end advances to scene 2")

        b.run("click", "#info-open")
        b.until(
            "document.getElementById('info').open && document.querySelector('#info img').naturalWidth > 100",
            "infographic dialog",
        )
        shot("infographic")
        b.run("press", "Escape")
        b.until("!document.getElementById('info').open", "infographic close")
        checks.append("infographic opens in one click and closes with Escape")

        tag = b.js("document.querySelector('#not-covered').tagName")
        if tag == "DETAILS":
            b.run("scrollintoview", "#not-covered")
            if b.js("document.getElementById('not-covered').open"):
                raise Fail("Not covered initially open")
            b.run("click", "#not-covered summary")
            b.until("document.getElementById('not-covered').open", "Not covered toggle")
            shot("notcovered-open")
        summary, items, links = b.js("""(() => {
            const panel = document.querySelector('#not-covered');
            return [(panel.querySelector('summary') || panel).textContent,
                    panel.querySelectorAll('li').length,
                    Array.from(panel.querySelectorAll('a'), a => [a.textContent, a.getAttribute('href') || ''])];
        })()""")
        check_coverage(board, captured, tag, summary, items, links)
        checks.append(f"{summary}; {items} entries")

        errors = b.run("errors")
        if errors and "no errors" not in errors.lower() and errors != "[]":
            raise Fail("page errors: " + errors[:300])

        seen: dict[str, str] = {}
        for name, digest in taken.items():
            if digest in seen:
                raise Fail(name + ".png is byte-identical to " + seen[digest] + ".png")
            seen[digest] = name
        (shots / "report.json").write_text(
            json.dumps(
                {
                    "page": str(page),
                    "page_sha256": hashlib.sha256(page.read_bytes()).hexdigest(),
                    "checks": checks,
                    "shots": taken,
                    "github_sample": sample,
                    "verdict": "pass",
                },
                indent=2,
            )
        )
        print(f"PASS: {len(taken)} states, all screenshots differ")
        for line in checks:
            print("  " + line)
        return 0
    except Fail as error:
        (shots / "report.json").write_text(
            json.dumps(
                {
                    "page": str(page),
                    "verdict": "fail",
                    "error": str(error),
                    "checks": checks,
                    "shots": taken,
                },
                indent=2,
            )
        )
        print("FAIL: " + str(error))
        return 1
    finally:
        server.shutdown()
        with contextlib.suppress(Fail):
            b.run("close")


if __name__ == "__main__":
    sys.exit(main())
