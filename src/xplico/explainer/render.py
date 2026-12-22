"""Frame-by-frame render of a checked board: Chromium seeks, ffmpeg encodes. Never realtime."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from collections.abc import Awaitable, Coroutine, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from xplico.explainer import highlight
from xplico.explainer.check import verify_board
from xplico.explainer.diffrows import diff_layout, pair_rows, prepare, wrap_row
from xplico.explainer.evidence import copy_shots, load_evidence
from xplico.explainer.jointest import document
from xplico.explainer.jointest import run as join_run
from xplico.explainer.media import FPS as FPS
from xplico.explainer.media import verify_media
from xplico.explainer.page import files_url
from xplico.explainer.themes import DEFAULT_LOOK, Look, look
from xplico.explainer.timing import check_stamped_cues, fit_sentences
from xplico.explainer.voice import Backend
from xplico.fonts import FONT_BOOTSTRAP_JS, FONT_WAIT_JS, font_face_css, font_license_notice
from xplico.install import playwright_install, tool_install
from xplico.tones import key_script

ASSETS = Path(__file__).resolve().parent / "assets"
# Keeping Chromium's normal vsync pacing avoids redundant compositor frames between
# `seek` and `captureScreenshot`. macOS Metal rasterization cuts capture CPU further.
CHROMIUM_ARGS: list[str] = (
    ["--use-gl=angle", "--use-angle=metal", "--enable-gpu-rasterization", "--ignore-gpu-blocklist"]
    if sys.platform == "darwin"
    else []
)

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>{css}{look}</style></head>
<body class="video">{licenses}<div id="app" class="emount"><div class="escale" id="scale"></div></div>
<script>window.BOARD = {board};</script>{key}<script>{js}
{fonts}.then(() => xplicoMount(document.getElementById('scale'), window.BOARD, null));</script></body></html>"""

# The progress bar ticks every frame while the stage holds still between cues. A run of
# frames with the same DOM state except the bar shares one Chromium capture; only its
# 6 px bar strip is painted per frame. Any transition, cue, or continuous look motion
# changes the stage DOM, so those frames always capture fresh pixels from Chromium.
STATIC_RUNS_JS = """([total, fps]) => {
  const scale = document.getElementById('scale');
  const kids = [...scale.children];
  const bar = kids[kids.length - 1];
  const pre = kids.slice(0, -1);
  const read = () => pre.map(e => e.outerHTML).join('');
  const widths = new Array(total);
  const runs = [];
  let prev = null, start = 0;
  for (let n = 0; n < total; n++) {
    window.seek(n / fps);
    widths[n] = Math.round(bar.getBoundingClientRect().width);
    const sig = read();
    if (sig !== prev) {
      if (n > 0) runs.push([start, n - 1]);
      start = n;
      prev = sig;
    }
  }
  runs.push([start, total - 1]);
  return {runs, widths};
}"""

BAR_GEOMETRY_JS = """() => {
  const bar = document.querySelector('.ebar');
  const r = bar.getBoundingClientRect();
  return {color: getComputedStyle(bar).backgroundColor, y: Math.round(r.top),
          h: Math.round(r.height), w: window.innerWidth, duration: window.xplicoTour.duration};
}"""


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
            f"Playwright is not installed. Run `{tool_install()}`, then run "
            f"`{playwright_install()}`. In a repo checkout, run "
            f"`uv sync --python 3.12 --extra video` and `uv run {playwright_install()}`."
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


def _audio_timeout(duration: float, clips: int = 0) -> float:
    # Audio work scales with clip count and duration, so it must not hit a fixed total cap.
    return max(_stall_timeout(), duration * 2.0 + clips * 0.1)


def _run_audio_ffmpeg(command: list[str], *, duration: float, clips: int, what: str) -> None:
    timeout = _audio_timeout(duration, clips)
    try:
        subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            check=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise RenderError(f"{what} stalled and did not finish within {timeout:g}s") from error


def mix_narration(clips: list[tuple[float, Path]], cursor: float, out: Path) -> None:
    """Sum 48 kHz mono PCM16 clips at their offsets into one padded narration WAV.

    Uses in-process arithmetic so concurrent CI workers cannot trigger ffmpeg 8.0
    multi-input filter deadlocks; the output is the same clamped 16-bit sum.
    """
    import numpy as np

    total = round(cursor * 48000)
    mixed = np.zeros(total, dtype=np.int64)
    for t, wav in clips:
        try:
            with wave.open(str(wav), "rb") as clip:
                layout = (clip.getnchannels(), clip.getsampwidth(), clip.getframerate())
                if layout != (1, 2, 48000):
                    raise RenderError(f"narration clip {wav} must be 48 kHz mono PCM16")
                frames = clip.readframes(clip.getnframes())
        except (OSError, wave.Error) as error:
            raise RenderError(f"cannot read narration clip {wav}: {error}") from error
        samples = np.frombuffer(frames, dtype="<i2").astype(np.int64)
        start = int(round(t * 1000)) * 48
        if start < 0 or start >= total:
            continue
        take = min(samples.size, total - start)
        mixed[start : start + take] += samples[:take]
    pcm = np.clip(mixed, -32768, 32767).astype("<i2")
    try:
        with wave.open(str(out), "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(48000)
            target.writeframes(pcm.tobytes())
    except OSError as error:
        raise RenderError(f"cannot write narration mix {out}: {error}") from error


def silence(cursor: float, out: Path) -> None:
    _run_audio_ffmpeg(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi",
         "-i", "anullsrc=r=48000:cl=mono", "-t", f"{cursor:.3f}",
         "-ar", "48000", "-ac", "1", str(out)],
        duration=cursor,
        clips=0,
        what="ffmpeg silence",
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
    count = int(os.environ.get("XPLICO_RENDER_WORKERS") or min(4, os.cpu_count() or 1))
    return max(1, min(count, total_frames))


_DEFAULT_STALL_TIMEOUT = 120.0
_DEFAULT_LOCK_TIMEOUT = 300.0
_DEFAULT_TEARDOWN_TIMEOUT = 10.0


def _env_seconds(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as error:
        raise RenderError(f"{name} must be a number of seconds, got {raw!r}") from error
    if value <= 0 or not math.isfinite(value):
        raise RenderError(f"{name} must be positive seconds, got {raw!r}")
    return value


def _stall_timeout() -> float:
    return _env_seconds("XPLICO_RENDER_STALL_TIMEOUT", _DEFAULT_STALL_TIMEOUT)


def _lock_timeout() -> float:
    return _env_seconds("XPLICO_RENDER_LOCK_TIMEOUT", _DEFAULT_LOCK_TIMEOUT)


@contextlib.contextmanager
def _render_slot(timeout: float | None = None) -> Iterator[None]:
    """Cap concurrent video renders under xdist to avoid Chromium/ffmpeg thrash."""
    if not os.environ.get("PYTEST_XDIST_WORKER"):
        yield
        return
    try:
        import fcntl
    except ImportError:  # pragma: no cover - Windows has no fcntl; tests skip video.
        yield
        return
    wait = _lock_timeout() if timeout is None else timeout
    deadline = time.monotonic() + wait
    slots = max(1, int(os.environ.get("XPLICO_RENDER_SLOTS") or "2"))
    handles: list[Any] = []
    try:
        while not handles:
            for slot in range(slots):
                lock = Path(tempfile.gettempdir()) / f"xplico-render-{slot}.lock"
                handle = lock.open("a")
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    handle.close()
                    continue
                handles.append(handle)
                break
            if not handles:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RenderError(
                        f"no render slot became free within {wait:g}s; "
                        "another render may be stalled"
                    )
                time.sleep(min(0.05, remaining))
        yield
    finally:
        for handle in handles:
            with contextlib.suppress(OSError):
                fcntl.flock(handle, fcntl.LOCK_UN)
            handle.close()


def _close_ffmpeg_stdin(process: asyncio.subprocess.Process) -> None:
    stdin = process.stdin
    if stdin is not None and not stdin.is_closing():
        with contextlib.suppress(OSError):
            stdin.close()


async def _stop_ffmpeg(process: asyncio.subprocess.Process, timeout: float) -> None:
    _close_ffmpeg_stdin(process)
    if process.returncode is None:
        with contextlib.suppress(OSError):
            process.terminate()
    if process.returncode is None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(process.wait(), timeout=timeout)
    if process.returncode is None:
        with contextlib.suppress(OSError):
            process.kill()
    if process.returncode is None:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(process.wait(), timeout=timeout)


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

    timeout = _stall_timeout()
    teardown = min(_DEFAULT_TEARDOWN_TIMEOUT, timeout)
    pending: set[asyncio.Task[Any]] = set()

    def _retire(task: asyncio.Task[Any]) -> None:
        pending.discard(task)
        if not task.cancelled():
            with contextlib.suppress(BaseException):
                task.exception()

    def _track(task: asyncio.Task[Any]) -> None:
        if task.done():
            _retire(task)
            return
        pending.add(task)
        task.add_done_callback(_retire)

    def _cancel_task(task: asyncio.Task[Any]) -> None:
        if not task.done():
            task.cancel()
            _track(task)
        elif not task.cancelled():
            with contextlib.suppress(BaseException):
                task.exception()

    async def _bounded(awaitable: Awaitable[Any], what: str, *, stalled: str | None = None) -> Any:
        task = asyncio.ensure_future(awaitable)
        try:
            done, _ = await asyncio.wait({task}, timeout=timeout)
        except BaseException:
            _cancel_task(task)
            raise
        if task in done:
            return task.result()
        _cancel_task(task)
        raise RenderError(stalled or f"{what} stalled (no progress for {timeout:g}s)")

    async def _close_bounded(awaitable: Awaitable[Any], limit: float) -> bool:
        task = asyncio.ensure_future(awaitable)
        try:
            done, _ = await asyncio.wait({task}, timeout=limit)
        except BaseException:
            _cancel_task(task)
            raise
        if task in done:
            task.result()
            return True
        _cancel_task(task)
        return False

    async def _gather(awaitables: list[Coroutine[Any, Any, Any]]) -> list[Any]:
        tasks: list[asyncio.Task[Any]] = [asyncio.create_task(item) for item in awaitables]
        try:
            return await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

    manager = async_playwright()

    def _driver_process() -> asyncio.subprocess.Process | None:
        connection = getattr(manager, "_connection", None)
        transport = getattr(connection, "_transport", None)
        proc = getattr(transport, "_proc", None)
        return proc if isinstance(proc, asyncio.subprocess.Process) else None

    async def _terminate_driver() -> None:
        proc = _driver_process()
        if proc is None or proc.returncode is not None:
            return
        with contextlib.suppress(OSError):
            proc.terminate()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(proc.wait(), timeout=min(0.2, teardown))
        if proc.returncode is None:
            with contextlib.suppress(OSError):
                proc.kill()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(proc.wait(), timeout=teardown)

    async def _close_browsers(targets: list[Any]) -> None:
        deadline = time.monotonic() + teardown
        force_driver = False
        try:
            for target in targets:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not await _close_bounded(target.close(), remaining):
                    force_driver = True
                    break
        except BaseException as error:
            await _terminate_driver()
            if isinstance(error, Exception):
                raise RenderError(f"Playwright browser close failed: {error}") from error
            raise
        if pending and not force_driver:
            remaining = deadline - time.monotonic()
            if remaining > 0:
                await asyncio.wait(list(pending), timeout=remaining)
            force_driver = bool(pending)
        if force_driver:
            await _terminate_driver()

    async def _shutdown_manager(entered: bool) -> None:
        teardown_error: BaseException | None = None
        if not entered:
            await _terminate_driver()
        else:
            exit_task = asyncio.ensure_future(manager.__aexit__(None, None, None))
            try:
                done, _ = await asyncio.wait({exit_task}, timeout=teardown)
                if exit_task not in done:
                    await _terminate_driver()
                    done, _ = await asyncio.wait({exit_task}, timeout=teardown)
                if exit_task in done:
                    try:
                        exit_task.result()
                    except BaseException as error:
                        teardown_error = error
                        await _terminate_driver()
                else:
                    _cancel_task(exit_task)
            except BaseException:
                _cancel_task(exit_task)
                raise
        if pending:
            await asyncio.wait(list(pending), timeout=teardown)
        if teardown_error is not None:
            if isinstance(teardown_error, Exception):
                raise RenderError(
                    f"Playwright teardown failed: {teardown_error}"
                ) from teardown_error
            raise teardown_error

    entered = False
    browsers: list[Any] = []
    primary_error: BaseException | None = None
    try:
        pw = await _bounded(manager.__aenter__(), "Playwright start")
        entered = True

        async def _launch() -> Any:
            try:
                return await _bounded(pw.chromium.launch(args=CHROMIUM_ARGS), "Chromium launch")
            except RenderError:
                raise
            except Exception as error:  # noqa: BLE001
                raise RenderError(
                    f"Chromium cannot launch ({str(error).splitlines()[0]}). "
                    f"Run `{playwright_install()}`."
                ) from error

        browser = await _launch()
        browsers = [browser]
        try:
            errors: list[str] = []

            async def _open_page(target: Any, *, wait_screens: bool = False) -> Any:
                p = await _bounded(
                    target.new_page(viewport={"width": 1920, "height": 1080}, color_scheme="light"),
                    "Chromium page open",
                )
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.on(
                    "console",
                    lambda msg: errors.append(msg.text) if msg.type == "error" else None,
                )
                await _bounded(p.goto(player_uri), "Playwright page load")
                await _bounded(p.evaluate(FONT_WAIT_JS), "Playwright font load")
                await _bounded(
                    p.wait_for_function("window.ready === true", timeout=15000),
                    "Playwright page ready",
                )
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
            dom_errs = await _bounded(
                page.evaluate(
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
                ),
                "Chromium DOM validation",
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
                loaded = await _bounded(
                    page.evaluate(
                        "() => [...document.querySelectorAll('.screens .sframe img')].map(function(i){return {src: i.getAttribute('src'), w: i.naturalWidth}})"
                    ),
                    "Chromium screen check",
                )
                bad = [e for e in loaded if not e.get("w")]
                if bad or len(loaded) != screens_total:
                    raise RenderError("screens images failed to load: " + repr(loaded))

            warnings = list(
                await _bounded(
                    page.evaluate("window.lint || []"),
                    "Chromium lint check",
                )
            )
            overlaps = [w for w in warnings if "overlaps code" in w]
            if overlaps:
                raise RenderError("callout covers code:\n  " + "\n  ".join(overlaps))

            keys = out / "keys"
            keys.mkdir(exist_ok=True)
            for s in board["scenes"]:
                for tag, tt in (("a", (s["start"] + s["end"]) / 2), ("b", s["end"] - 0.45)):
                    await _bounded(
                        page.evaluate(f"seek({tt})"),
                        f"Chromium key seek {s['i']:02d}{tag}",
                    )
                    await _bounded(
                        page.screenshot(path=str(keys / f"{s['i']:02d}{tag}.png")),
                        f"Chromium key screenshot {s['i']:02d}{tag}",
                    )

            if not keys_only:
                total = int(round(duration * FPS)) + 1
                workers = _render_workers(total)
                meta = await _bounded(
                    page.evaluate(BAR_GEOMETRY_JS),
                    "Chromium bar geometry read",
                )
                width = int(meta["w"])
                bar_y, bar_h = int(meta["y"]), int(meta["h"])
                match = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", str(meta["color"]))
                if match is None:
                    raise RenderError(f"unexpected progress bar color: {meta['color']!r}")
                pixel = bytes([int(match.group(i)) for i in (1, 2, 3)] + [255])
                det = await _bounded(
                    page.evaluate(STATIC_RUNS_JS, [total, FPS]),
                    "Chromium static frame scan",
                )
                runs = [(int(a), int(b)) for a, b in det["runs"]]
                widths = det["widths"]
                bar_strip = pixel * width
                overlay = bytearray(total * width * 4)
                for a, b in runs:
                    if b <= a:
                        continue
                    for n in range(a, b + 1):
                        w_px = min(max(int(widths[n]), 0), width)
                        if w_px:
                            off = n * width * 4
                            overlay[off : off + w_px * 4] = bar_strip[: w_px * 4]
                # One Chromium GPU process caps capture near 105 fps; two browser processes
                # let the frame pool keep every worker busy without multiplying memory badly.
                for _ in range(min(workers, 2) - 1):
                    browsers.append(await _launch())
                opened = await _gather(
                    [
                        _open_page(
                            browsers[i % len(browsers)],
                            wait_screens=bool(screens_total),
                        )
                        for i in range(1, workers)
                    ]
                )
                pages = [page, *opened]
                sessions = [
                    await _bounded(
                        p.context.new_cdp_session(p),
                        "Chromium CDP session open",
                    )
                    for p in pages
                ]
                ov_fd, ov_path = tempfile.mkstemp(suffix=".raw")
                try:
                    with os.fdopen(ov_fd, "wb") as handle:
                        handle.write(overlay)
                    mp4 = out / "video.mp4"
                    ffmpeg = await asyncio.create_subprocess_exec(
                        "ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS),
                        "-c:v", "mjpeg", "-i", "-",
                        "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{width}x1",
                        "-r", str(FPS), "-i", ov_path, "-i", str(narration),
                        "-filter_complex",
                        f"[0:v]scale=out_range=tv,format=yuv420p[b];"
                        f"[1:v]scale={width}:{bar_h}:flags=neighbor,format=rgba[o];"
                        f"[b][o]overlay=0:{bar_y}:format=yuv420[v]",
                        "-map", "[v]", "-map", "2:a",
                        "-c:v", "libx264", "-threads", "2",
                        "-preset", os.environ.get("XPLICO_X264_PRESET") or "veryfast",
                        "-crf", "18", "-c:a", "aac", "-b:a", "160k",
                        "-shortest", "-movflags", "+faststart", str(mp4),
                        stdin=asyncio.subprocess.PIPE,
                    )  # fmt: skip
                    assert ffmpeg.stdin is not None
                    frames_q: asyncio.Queue[tuple[bytes, int] | None] = asyncio.Queue(maxsize=64)

                    async def _grab(p: Any, cdp: Any, frame: int, hide_bar: bool) -> bytes:
                        script = f"seek({frame / FPS})"
                        if hide_bar:
                            script += ";document.querySelector('.ebar').style.width = '0%'"
                        await _bounded(
                            p.evaluate(script),
                            "Chromium seek",
                            stalled=f"Chromium seek stalled on frame {frame} for {timeout:g}s",
                        )
                        shot = await _bounded(
                            cdp.send(
                                "Page.captureScreenshot",
                                {"format": "jpeg", "quality": 92, "optimizeForSpeed": True},
                            ),
                            "Chromium capture",
                            stalled=f"Chromium capture stalled on frame {frame} for {timeout:g}s",
                        )
                        return base64.b64decode(shot["data"])

                    async def _write_frames() -> None:
                        stdin = ffmpeg.stdin
                        assert stdin is not None
                        while True:
                            item = await frames_q.get()
                            if item is None:
                                return
                            jpg, count = item
                            for _ in range(count):
                                if ffmpeg.returncode is not None:
                                    if ffmpeg.returncode != 0:
                                        raise RenderError("ffmpeg failed while encoding video.mp4")
                                    raise RenderError(
                                        "ffmpeg input failed: ffmpeg exited before all frames"
                                    )
                                try:
                                    stdin.write(jpg)
                                    await asyncio.wait_for(stdin.drain(), timeout=timeout)
                                except TimeoutError as error:
                                    raise RenderError(
                                        f"ffmpeg input stalled for {timeout:g}s "
                                        "without accepting frames"
                                    ) from error
                                except (OSError, RuntimeError) as error:
                                    raise RenderError(f"ffmpeg input failed: {error}") from error

                    async def _put_frame(item: tuple[bytes, int] | None) -> None:
                        try:
                            await asyncio.wait_for(frames_q.put(item), timeout=timeout)
                        except TimeoutError as error:
                            raise RenderError(
                                f"render frame queue stalled for {timeout:g}s"
                            ) from error

                    async def _produce() -> None:
                        for base in range(0, len(runs), workers):
                            batch = runs[base : base + workers]
                            frames = await _gather(
                                [
                                    _grab(pages[i], sessions[i], a, b > a)
                                    for i, (a, b) in enumerate(batch)
                                ]
                            )
                            for (a, b), jpg in zip(batch, frames, strict=True):
                                await _put_frame((jpg, b - a + 1))
                        await _put_frame(None)

                    async def _watch_ffmpeg() -> None:
                        returncode = await ffmpeg.wait()
                        if returncode != 0:
                            raise RenderError("ffmpeg failed while encoding video.mp4")
                        raise RenderError("ffmpeg input failed: ffmpeg exited before all frames")

                    async def _pipeline() -> None:
                        producer = asyncio.create_task(_produce())
                        writer = asyncio.create_task(_write_frames())
                        watcher = asyncio.create_task(_watch_ffmpeg())
                        try:
                            active: set[asyncio.Task[Any]] = {producer, writer, watcher}
                            while not (producer.done() and writer.done()):
                                done, active = await asyncio.wait(
                                    active, return_when=asyncio.FIRST_COMPLETED
                                )
                                for task in (producer, writer):
                                    if task in done:
                                        task.result()
                                if watcher in done:
                                    watcher.result()
                                if producer.done() and writer.done():
                                    break
                        except BaseException:
                            for task in (producer, writer, watcher):
                                task.cancel()
                            await asyncio.gather(producer, writer, watcher, return_exceptions=True)
                            raise
                        finally:
                            if not watcher.done():
                                watcher.cancel()
                            await asyncio.gather(watcher, return_exceptions=True)

                    try:
                        await _pipeline()
                        _close_ffmpeg_stdin(ffmpeg)
                        try:
                            returncode = await asyncio.wait_for(ffmpeg.wait(), timeout=timeout)
                        except TimeoutError as error:
                            raise RenderError(
                                f"ffmpeg stalled finishing video.mp4 after {timeout:g}s"
                            ) from error
                        if returncode != 0:
                            raise RenderError("ffmpeg failed while encoding video.mp4")
                    finally:
                        if ffmpeg.returncode is None:
                            await _stop_ffmpeg(ffmpeg, teardown)
                finally:
                    with contextlib.suppress(OSError):
                        os.unlink(ov_path)

            if errors:
                raise RenderError("page errors: " + " | ".join(errors))
            return warnings
        except BaseException as error:
            primary_error = error
            raise
        finally:
            try:
                await _close_browsers(browsers)
            except Exception:
                if primary_error is None:
                    raise
    except BaseException as error:
        if primary_error is None:
            primary_error = error
        raise
    finally:
        try:
            await _shutdown_manager(entered)
        except Exception:
            if primary_error is None:
                raise


def _render_cache_root() -> Path | None:
    uid = os.environ.get("PYTEST_XDIST_TESTRUNUID")
    if not uid:
        return None
    root = Path(tempfile.gettempdir()) / f"xplico-render-cache-{uid}"
    root.mkdir(parents=True, exist_ok=True)
    return root


@contextlib.contextmanager
def _cache_lock(path: Path, timeout: float | None = None) -> Iterator[None]:
    try:
        import fcntl
    except ImportError:  # pragma: no cover - Windows has no fcntl; tests skip video.
        yield
        return
    wait = _lock_timeout() if timeout is None else timeout
    deadline = time.monotonic() + wait
    with path.open("a") as handle:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RenderError(
                        f"render cache lock {path.name} stayed busy for {wait:g}s; "
                        "another render may be stalled"
                    ) from None
                time.sleep(min(0.05, remaining))
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _restore_cached(entry: Path, out: Path, keys_only: bool = False) -> list[str] | None:
    meta_path = entry / "meta.json"
    video = entry / "video.mp4"
    if not meta_path.is_file() or (not keys_only and not video.is_file()):
        return None
    metadata = json.loads(meta_path.read_text())
    warnings = [str(w) for w in metadata.get("warnings", [])]
    if not keys_only:
        shutil.copyfile(video, out / "video.mp4")
    cached_keys = entry / "keys"
    if cached_keys.is_dir():
        keys = out / "keys"
        keys.mkdir(exist_ok=True)
        for png in cached_keys.glob("*.png"):
            shutil.copyfile(png, keys / png.name)
    return warnings


def _store_cached(entry: Path, out: Path, warnings: list[str], keys_only: bool = False) -> None:
    tmp = entry.with_name(f"{entry.name}.tmp.{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    if not keys_only:
        shutil.copyfile(out / "video.mp4", tmp / "video.mp4")
    if (out / "keys").is_dir():
        shutil.copytree(out / "keys", tmp / "keys")
    (tmp / "meta.json").write_text(json.dumps({"warnings": warnings}))
    os.replace(tmp, entry)


def _evidence_digest(out: Path) -> bytes:
    digest = hashlib.sha256()
    evidence = out / "evidence"
    if evidence.is_dir():
        for path in sorted(p for p in evidence.rglob("*") if p.is_file()):
            digest.update(path.relative_to(out).as_posix().encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.digest()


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
            css=font_face_css() + (ASSETS / "engine.css").read_text(),
            look=theme.css(),
            board=board_json(board),
            key=key_script(theme.ink),
            js=(ASSETS / "engine.js").read_text(),
            fonts=FONT_BOOTSTRAP_JS,
            licenses=font_license_notice(),
        )
    )
    cache = _render_cache_root()
    if cache is None:
        if keys_only:
            return asyncio.run(
                _record_async(board, out, narration, duration, player.resolve().as_uri(), keys_only)
            )
        with _render_slot():
            return asyncio.run(
                _record_async(board, out, narration, duration, player.resolve().as_uri(), keys_only)
            )
    digest = hashlib.sha256()
    digest.update(f"{duration}\0{'keys' if keys_only else 'video'}\0".encode())
    digest.update(player.read_bytes())
    digest.update(b"\0")
    digest.update(_evidence_digest(out))
    if not keys_only:
        digest.update(narration.read_bytes())
    entry = cache / digest.hexdigest()
    with _cache_lock(cache / f"{entry.name}.lock"):
        warnings = _restore_cached(entry, out, keys_only=keys_only)
        if warnings is not None:
            return warnings
        if keys_only:
            warnings = asyncio.run(
                _record_async(board, out, narration, duration, player.resolve().as_uri(), keys_only)
            )
        else:
            with _render_slot():
                warnings = asyncio.run(
                    _record_async(
                        board, out, narration, duration, player.resolve().as_uri(), keys_only
                    )
                )
        _store_cached(entry, out, warnings, keys_only=keys_only)
        return warnings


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
