"""Frame-by-frame render of a checked board: Chromium seeks, ffmpeg encodes. Never realtime."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from explico.explainer import highlight
from explico.explainer.check import verify_board
from explico.explainer.diffrows import diff_layout, pair_rows, prepare, wrap_row
from explico.explainer.evidence import copy_shots, load_evidence
from explico.explainer.jointest import document
from explico.explainer.jointest import run as join_run
from explico.explainer.media import FPS as FPS
from explico.explainer.media import verify_media
from explico.explainer.page import files_url
from explico.explainer.themes import DEFAULT_LOOK, Look, look
from explico.explainer.timing import check_stamped_cues, fit_sentences
from explico.explainer.voice import Backend
from explico.tones import key_script

ASSETS = Path(__file__).resolve().parent / "assets"
# Chromium otherwise waits for its 60 Hz compositor vsync before each screenshot;
# the flag removes that wait and keeps the recorded pixels unchanged.
CHROMIUM_ARGS = ["--disable-frame-rate-limit"]

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>{css}{look}</style></head>
<body class="video"><div id="app" class="emount"><div class="escale" id="scale"></div></div>
<script>window.BOARD = {board};</script>{key}<script>{js}
explicoMount(document.getElementById('scale'), window.BOARD, null);</script></body></html>"""


class RenderError(RuntimeError):
    """A missing tool or a failed render, worded for the person running the CLI."""


@dataclass(frozen=True)
class Rendered:
    duration: float
    frames: int
    layout_warnings: list[str]
    log: list[dict[str, Any]]


def check_tools(*, need_video: bool = True) -> None:
    if need_video and not shutil.which("ffmpeg"):
        raise RenderError("ffmpeg is not on PATH. Install it (for example `brew install ffmpeg`).")
    if need_video and not shutil.which("ffprobe"):
        raise RenderError("ffprobe is not on PATH. Install it (for example `brew install ffmpeg`).")
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError as error:
        raise RenderError(
            'Playwright is not installed. Run `uv tool install "explico[video] @ '
            'git+https://github.com/komaksym/explico"` (or `uv sync --extra video` '
            "inside a repo checkout), then `playwright install chromium`."
        ) from error


def layout(scene: dict[str, Any], m: dict[str, Any]) -> None:
    sym = {s["id"]: s for s in m["symbols"]}
    known = {(e["source"], e["target"]): e["status"] for e in m["edges"]}
    edges = []

    for e in scene["edges"]:
        src, dst = (e[0], e[1]) if isinstance(e, list) else (e["s"], e["t"])
        edges.append(
            {
                "s": src,
                "t": dst,
                "status": known.get((src, dst), e["status"] if isinstance(e, dict) else "kept"),
            }
        )

    depth = {i: 0 for i in scene["nodes"]}
    for _ in scene["nodes"]:
        for e in edges:
            depth[e["t"]] = max(depth[e["t"]], depth[e["s"]] + 1)

    columns: dict[int, list[str]] = {}
    for i in scene["nodes"]:
        columns.setdefault(depth[i], []).append(i)

    nodes, x, h, gap_x, gap_y = [], 0.0, 92, 150, 34
    for d in sorted(columns):
        col = columns[d]
        widths = [max(len(sym[i]["qualname"]) * 18.1, len(sym[i]["path"]) * 10.9) + 64 for i in col]
        span = len(col) * h + (len(col) - 1) * gap_y
        for k, (i, w) in enumerate(zip(col, widths, strict=True)):
            nodes.append(
                {
                    "id": i,
                    "label": sym[i]["qualname"],
                    "sub": sym[i]["path"],
                    "status": sym[i]["status"],
                    "x": x + (max(widths) - w) / 2,
                    "y": -span / 2 + k * (h + gap_y),
                    "w": w,
                    "h": h,
                }
            )
        x += max(widths) + gap_x

    scene["nodes"], scene["edges"] = nodes, edges


def _is_comment_line(text: str) -> bool:
    stripped = text.lstrip()
    return stripped == "*" or stripped.startswith(("#", "//", "/*", "*/", "* ", '"""', "'''"))


def _pick_group_cite(
    word: str, cites: list[dict[str, Any]], texts: dict[tuple[str, str], str]
) -> str | None:
    if not word:
        return None
    boundary = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)")
    best_rank: tuple[int, int, int] | None = None
    best_line: str | None = None
    for idx, c in enumerate(cites):
        path, n = c["line"].rsplit(":", 1)
        key = ("-" + n[1:]) if n.startswith("-") else ("+" + n)
        line_text = texts.get((path, key), "")
        if word not in line_text:
            continue
        rank = (
            0 if boundary.search(line_text) else 1,
            1 if _is_comment_line(line_text) else 0,
            idx,
        )
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best_line = c["line"]
    return best_line


def fill(
    board: dict[str, Any],
    m: dict[str, Any],
    facts: dict[str, Any],
    git_dir: str | None = None,
    evidence_dir: Path | str | None = None,
) -> None:
    repo, number = m["pr"].split("/")[1].split("#")
    owner_repo = m["pr"].split("#")[0]
    commit = "https://github.com/" + owner_repo + "/commit/"
    added = sum(f["added"] for f in m["brief"]["files"])
    removed = sum(f["removed"] for f in m["brief"]["files"])
    board["header"] = f"<b>{repo} #{number}</b> · {m['author']}"
    values = {k: v for k, v in facts.items() if isinstance(v, int)}
    texts = {
        (f["path"], ("-" + str(ln["old"])) if ln.get("op") == "-" else ("+" + str(ln["new"]))): str(
            ln.get("text", "")
        )
        for f in m.get("files", [])
        for h in f.get("hunks", [])
        for ln in h.get("lines", [])
    }

    for i, s in enumerate(board["scenes"]):
        s["i"] = i
        receipts = s.get("cite", [])[:4]
        cites = [re.sub(r":-(\d+)$", r":\1 (old)", c["line"].rsplit("/", 1)[-1]) for c in receipts]
        s["footer"] = ("receipts   " + "  ·  ".join(cites)) if cites else ""
        s["footer_parts"] = []
        for k, (c, label) in enumerate(zip(receipts, cites, strict=True)):
            path, n = c["line"].rsplit(":", 1)
            url = files_url(owner_repo, number, path, abs(int(n)), int(n) < 0)
            s["footer_parts"] += [
                {"text": "  ·  " if k else "receipts   "},
                {"text": label, "url": url},
            ]

        if s["type"] == "title":
            # The title types one plain character at a time, so a code span drops its backticks.
            s["title"] = str(m["title"]).replace("`", "")
            s["meta"] = (
                f'<span class="add">+{added}</span> <span class="del">−{removed}</span> · '
                f'<a href="https://github.com/{owner_repo}/pull/{number}" target="_blank" rel="noopener">{m["pr"]}</a>'
            )
            s["footer"] = f"base {m['base_sha'][:7]}  →  head {m['head_sha'][:7]}"
            s["footer_parts"] = [
                {"text": "base "},
                {"text": m["base_sha"][:7], "url": commit + m["base_sha"]},
                {"text": "  →  head "},
                {"text": m["head_sha"][:7], "url": commit + m["head_sha"]},
            ]
            segments, rest = [], s["title"]
            for claim in s.get("claims", []):
                before, _, rest = rest.partition(claim["text"])
                segments += [{"text": before}, {"text": claim["text"], "claim": claim["n"]}]
            if s.get("claims"):
                s["segments"] = segments + [{"text": rest}]
        if s["type"] == "groups":
            # Each box opens the cited line its name comes from, as the check grounded it.
            for g in s["groups"]:
                for it in g["items"]:
                    if it.get("line"):
                        it["url"] = _line_url(owner_repo, number, it["line"])
                        continue
                    word = it.get("ground", it["text"])
                    best_line = _pick_group_cite(word, s.get("cite", []), texts)
                    if best_line is not None:
                        it["line"] = best_line
                        it["url"] = _line_url(owner_repo, number, best_line)
        if s["type"] == "list":
            if "more" not in s:
                rest = facts["tests_added"] - len(s["items"])
                s["more"] = (
                    f"+ {rest} more" if s.get("big") == "{tests_added}" and rest > 0 else None
                )
            s["big"] = s.get("big", "").format(**values)
        for it in s.get("items", []) if s["type"] == "list" else []:
            it["url"] = _line_url(owner_repo, number, it["cite"])
        if s["type"] == "receipt":
            s["verdict"] = facts["verdicts"][i]
            s["footer"] = ""
            s["footer_parts"] = []
            for r in s["rows"]:
                if "line" in r:
                    r["url"] = _line_url(owner_repo, number, r["line"])
        if s["type"] == "stats":
            for c in s["cards"]:
                c["value"] = c["value"].format(**values)
        if s["type"] == "screens":
            for img in s.get("images", []):
                if isinstance(img, dict) and isinstance(img.get("path"), str):
                    name = Path(str(img["path"])).name
                    img.setdefault("src", f"evidence/{name}")
            if not s.get("source_url") and m.get("url"):
                s["source_url"] = str(m["url"])
            s["footer"] = ""
            s["footer_parts"] = []
        if s["type"] == "outro":
            s["url"] = (m.get("url") or "pr").removeprefix("https://")
            s.setdefault("fine", "")
        if s["type"] == "diff":
            code = [r for r in s["rows"] if "text" in r]
            s["cut"] = cut = prepare(s["rows"])
            nums = [r["num"] for r in code]
            s["gutter"] = math.ceil((len(str(max(nums))) + 1) * 0.72) if nums else 1
            fe = next((f for f in m["files"] if f["path"] == s["file"]), None)
            highlight.attach_tokens(
                s["rows"],
                s["file"],
                cut,
                git_dir,
                m["head_sha"],
                m["base_sha"],
                fe["hunks"] if fe else [],
            )
            pair_rows(s["rows"])
            for r in s["rows"]:
                if "text" not in r:
                    continue
                hang, breaks = wrap_row(r["tokens"], 72 - s["gutter"])
                r["hang"], r["breaks"] = hang, breaks
                r["url"] = files_url(
                    owner_repo, number, s["file"], int(r["num"]), r.get("op") == "-"
                )
            s["layout"] = diff_layout(s)
            s["lang"] = {
                ".py": "py",
                ".ts": "js",
                ".tsx": "js",
                ".js": "js",
                ".jsx": "js",
                ".mjs": "js",
            }.get(Path(s["file"]).suffix, "")
            s["footer"] = (
                f"receipts   {len(code)} lines quoted verbatim from the diff of {s['file'].rsplit('/', 1)[-1]}"
            )
            s["footer_parts"] = [
                {"text": f"receipts   {len(code)} lines quoted verbatim from the diff of "},
                {
                    "text": s["file"].rsplit("/", 1)[-1],
                    "url": files_url(owner_repo, number, s["file"]),
                },
            ]


def _line_url(owner_repo: str, number: str, cite: str) -> str:
    """GitHub Files-view link for a "path:n" cite; a negative n is a removed line."""
    path, n = cite.rsplit(":", 1)
    return files_url(owner_repo, number, path, abs(int(n)), int(n) < 0)


def join_gate(board: dict[str, Any], m: dict[str, Any], out: Path) -> None:
    """Write tokens_s<i>.json per diff scene and run the join test. Stops the build on failure."""
    for i, s in enumerate(board["scenes"]):
        if s["type"] != "diff":
            continue
        code = [r for r in s["rows"] if "text" in r]
        doc = document(s, i)
        (out / f"tokens_s{i}.json").write_text(json.dumps(doc))
        errs, rc = join_run(doc, m, [str(r["ref"]) for r in code])
        if rc != 0:
            raise RenderError(f"join gate failed for diff scene {i}:\n" + "\n".join(errs))


def board_json(board: dict[str, Any]) -> str:
    """Board JSON safe to inline in a <script> block: </script> never appears mid-string."""
    return json.dumps(board).replace("</", "<\\/")


def mix_narration(clips: list[tuple[float, Path]], cursor: float, out: Path) -> None:
    inputs, chains = [], []
    for n, (t, wav) in enumerate(clips):
        inputs += ["-i", str(wav)]
        chains.append(f"[{n}:a]adelay={int(round(t * 1000))}:all=1[a{n}]")
    mix = "".join(f"[a{n}]" for n in range(len(clips)))
    mix += (
        f"amix=inputs={len(clips)}:normalize=0:dropout_transition=0,apad,atrim=0:{cursor:.3f}[out]"
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains + [mix]),
         "-map", "[out]", "-ar", "48000", "-ac", "1", str(out)],
        check=True,
    )  # fmt: skip


def silence(cursor: float, out: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
         "-t", f"{cursor:.3f}", "-ar", "48000", "-ac", "1", str(out)],
        check=True,
    )  # fmt: skip


def overlapping_scenes(board: dict[str, Any]) -> list[str]:
    """Scene windows that overlap. The engine shows a scene only inside its own window,
    so overlapping windows would cut a scene before its fade; render refuses them."""
    scenes = board["scenes"]
    return [
        f"scene {b.get('i', n + 1)} starts at {float(b['start']):.3f}s, "
        f"before scene {a.get('i', n)} ends at {float(a['end']):.3f}s"
        for n, (a, b) in enumerate(zip(scenes, scenes[1:], strict=False))
        if float(b["start"]) < float(a["end"]) - 1e-6
    ]


def _render_workers(total_frames: int) -> int:
    count = int(os.environ.get("EXPLICO_RENDER_WORKERS") or min(4, os.cpu_count() or 1))
    return max(1, min(count, total_frames))


async def _record_async(
    board: dict[str, Any],
    out: Path,
    narration: Path,
    duration: float,
    player_uri: str,
    keys_only: bool,
) -> list[str]:
    from playwright.async_api import TimeoutError as PlaywrightTimeout
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(args=CHROMIUM_ARGS)
        except Exception as error:  # noqa: BLE001
            raise RenderError(
                f"Chromium cannot launch ({str(error).splitlines()[0]}). "
                "Run `playwright install chromium`."
            ) from error
        browsers = [browser]
        try:
            errors: list[str] = []

            async def _open_page(target: Any, *, wait_screens: bool = False) -> Any:
                p = await target.new_page(viewport={"width": 1920, "height": 1080})
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.on(
                    "console",
                    lambda msg: errors.append(msg.text) if msg.type == "error" else None,
                )
                await p.goto(player_uri)
                await p.wait_for_function("window.ready === true", timeout=15000)
                if wait_screens:
                    with contextlib.suppress(PlaywrightTimeout):
                        await p.wait_for_function(
                            "[...document.querySelectorAll('.screens .sframe img')].every(i => i.dataset.fit)",
                            timeout=15000,
                        )
                return p

            page = await _open_page(browser)
            if errors:
                raise RenderError("page errors: " + " | ".join(errors))
            diffs = [
                {
                    "i": s["i"],
                    "refs": [r["ref"] for r in s["rows"] if "text" in r],
                    "texts": [r["text"] for r in s["rows"] if "text" in r],
                }
                for s in board["scenes"]
                if s["type"] == "diff"
            ]
            dom_errs = await page.evaluate(
                """(diffs) => {
          const errs = [];
          const boxes = [...document.querySelectorAll('.diff .code')];
          if (boxes.length !== diffs.length) return [`${boxes.length} code boxes, expected ${diffs.length}`];
          boxes.forEach((box, i) => {
            const cts = [...box.querySelectorAll('.drow .ct')];
            const exp = diffs[i];
            if (cts.length !== exp.texts.length) { errs.push(`scene ${exp.i}: ${cts.length} .ct rows, expected ${exp.texts.length}`); return; }
            cts.forEach((ct, k) => { if (ct.textContent !== exp.texts[k]) errs.push(`scene ${exp.i} row ${exp.refs[k]}: DOM ${JSON.stringify(ct.textContent)} != ${JSON.stringify(exp.texts[k])}`); });
          });
          return errs;
        }""",
                diffs,
            )
            if dom_errs:
                raise RenderError("DOM text mismatch:\n  " + "\n  ".join(dom_errs))
            screens_total = sum(
                len(s.get("images", [])) for s in board["scenes"] if s.get("type") == "screens"
            )
            if screens_total:
                # The engine sizes each shot to its own aspect once it loads; record only after that.
                # A timeout falls through to the load check below, which names the unloaded image.
                with contextlib.suppress(PlaywrightTimeout):
                    await page.wait_for_function(
                        "[...document.querySelectorAll('.screens .sframe img')].every(i => i.dataset.fit)",
                        timeout=15000,
                    )
                loaded = await page.evaluate(
                    "() => [...document.querySelectorAll('.screens .sframe img')].map(function(i){return {src: i.getAttribute('src'), w: i.naturalWidth}})"
                )
                bad = [e for e in loaded if not e.get("w")]
                if bad or len(loaded) != screens_total:
                    raise RenderError("screens images failed to load: " + repr(loaded))

            warnings = list(await page.evaluate("window.lint || []"))
            overlaps = [w for w in warnings if "overlaps code" in w]
            if overlaps:
                raise RenderError("callout covers code:\n  " + "\n  ".join(overlaps))

            keys = out / "keys"
            keys.mkdir(exist_ok=True)
            for s in board["scenes"]:
                for tag, tt in (("a", (s["start"] + s["end"]) / 2), ("b", s["end"] - 0.45)):
                    await page.evaluate(f"seek({tt})")
                    await page.screenshot(path=str(keys / f"{s['i']:02d}{tag}.png"))

            if not keys_only:
                total = int(round(duration * FPS)) + 1
                workers = _render_workers(total)
                # One Chromium GPU process caps capture near 105 fps; two browser processes
                # let the frame pool keep every worker busy without multiplying memory badly.
                for _ in range(min(workers, 2) - 1):
                    browsers.append(await pw.chromium.launch(args=CHROMIUM_ARGS))
                pages = [
                    page,
                    *(
                        await asyncio.gather(
                            *(
                                _open_page(
                                    browsers[i % len(browsers)],
                                    wait_screens=bool(screens_total),
                                )
                                for i in range(1, workers)
                            )
                        )
                    ),
                ]
                mp4 = out / "video.mp4"
                ffmpeg = subprocess.Popen(
                    ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS),
                     "-c:v", "mjpeg", "-i", "-", "-i", str(narration),
                     "-vf", "scale=out_range=tv,format=yuv420p",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "160k",
                     "-shortest", "-movflags", "+faststart", str(mp4)],
                    stdin=subprocess.PIPE,
                )  # fmt: skip
                assert ffmpeg.stdin is not None

                sessions = [await p.context.new_cdp_session(p) for p in pages]

                async def _grab(p: Any, cdp: Any, frame: int) -> bytes:
                    await p.evaluate(f"seek({frame / FPS})")
                    shot = await cdp.send(
                        "Page.captureScreenshot",
                        {"format": "jpeg", "quality": 92, "optimizeForSpeed": True},
                    )
                    return base64.b64decode(shot["data"])

                try:
                    for base in range(0, total, workers):
                        batch = range(base, min(base + workers, total))
                        frames = await asyncio.gather(
                            *(_grab(pages[i], sessions[i], n) for i, n in enumerate(batch))
                        )
                        for jpg in frames:
                            ffmpeg.stdin.write(jpg)
                finally:
                    ffmpeg.stdin.close()
                if ffmpeg.wait() != 0:
                    raise RenderError("ffmpeg failed while encoding video.mp4")

            if errors:
                raise RenderError("page errors: " + " | ".join(errors))
            return warnings
        finally:
            for target in browsers:
                await target.close()


def record(
    board: dict[str, Any],
    out: Path,
    narration: Path,
    duration: float,
    theme: Look,
    keys_only: bool = False,
) -> list[str]:
    """Write player.html in the look, check its DOM, take key frames and record video.mp4."""
    overlaps = overlapping_scenes(board)
    if overlaps:
        raise RenderError("scene windows overlap:\n  " + "\n  ".join(overlaps))
    player = out / "player.html"
    player.write_text(
        PAGE.format(
            css=(ASSETS / "engine.css").read_text(),
            look=theme.css(),
            board=board_json(board),
            key=key_script(theme.ink),
            js=(ASSETS / "engine.js").read_text(),
        )
    )
    return asyncio.run(
        _record_async(board, out, narration, duration, player.resolve().as_uri(), keys_only)
    )


def render(
    board: dict[str, Any],
    m: dict[str, Any],
    facts: dict[str, Any],
    out: Path,
    backend: Backend,
    git_dir: str | None = None,
    keys_only: bool = False,
    evidence_dir: Path | str | None = None,
    look_name: str = DEFAULT_LOOK,
) -> Rendered:
    theme = look(look_name)
    check_tools(need_video=not keys_only)
    out.mkdir(parents=True, exist_ok=True)
    (out / "audio").mkdir(exist_ok=True)
    fill(board, m, facts, git_dir, evidence_dir)
    if evidence_dir is not None:
        copy_shots(board, Path(evidence_dir), out)
    join_gate(board, m, out)
    log: list[dict[str, Any]] = []
    cursor, clips = fit_sentences(board, backend, out / "audio", log)
    stamped = check_stamped_cues(board)
    if stamped:
        raise RenderError("cue timing failed after narration fit:\n" + "\n".join(stamped))
    for s in board["scenes"]:
        if s["type"] == "graph":
            layout(s, m)
    if log:
        (out / "phrases.json").write_text(json.dumps(log, indent=1))

    narration = out / "narration.wav"
    if not keys_only:
        if backend.has_audio:
            mix_narration(clips, cursor, narration)
        else:
            silence(cursor, narration)

    warnings = record(board, out, narration, cursor, theme, keys_only=keys_only)
    if not keys_only:
        try:
            verify_media(out / "video.mp4", narration, cursor)
        except ValueError as error:
            raise RenderError(str(error)) from error
    return Rendered(cursor, int(round(cursor * FPS)) + 1, warnings, log)


def render_board(
    board_path: Path,
    map_path: Path,
    out: Path,
    backend: Backend,
    git_dir: str | None = None,
    evidence_dir: Path | str | None = None,
    look_name: str = DEFAULT_LOOK,
) -> Rendered:
    """Check, fill and render a board file against a map file. Used by tests and the CLI."""
    board = json.loads(board_path.read_text())
    m = json.loads(map_path.read_text())
    folder = map_path.parent if evidence_dir is None else Path(evidence_dir)
    facts = verify_board(board, m, load_evidence(folder))
    return render(board, m, facts, out, backend, git_dir, evidence_dir=folder, look_name=look_name)
