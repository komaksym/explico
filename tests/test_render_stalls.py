"""Bounded recovery for stalled Playwright drivers and early ffmpeg exits."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import os
import signal
import sys
import time
import types
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from explico.explainer import render


def _require_posix() -> None:
    if os.name != "posix":
        pytest.skip("POSIX-only fake ffmpeg scripts and process signals")


@contextlib.contextmanager
def _fake_ffmpeg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, body: str) -> Iterator[Path]:
    _require_posix()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    pidfile = tmp_path / "ffmpeg.pid"
    script = bin_dir / "ffmpeg"
    script.write_text(
        f"#!{sys.executable}\n"
        "import os, sys, time\n"
        f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        f"{body}\n"
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    try:
        yield pidfile
    finally:
        if pidfile.exists():
            pid = int(pidfile.read_text())
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
            with contextlib.suppress(ChildProcessError, OSError):
                os.waitpid(pid, os.WNOHANG)


def _pid_alive(pidfile: Path) -> bool:
    _require_posix()
    if not pidfile.exists():
        return False
    try:
        os.kill(int(pidfile.read_text()), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _install_fake_playwright(
    monkeypatch: pytest.MonkeyPatch,
    *,
    runs: list[list[int]],
    seek_waits_for_driver: bool = False,
    capture_stuck: bool = False,
    close_waits_for_driver: bool = False,
    close_error: Exception | None = None,
    teardown_error: Exception | None = None,
    teardown_waits_for_driver: bool = True,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "browsers_closed": 0,
        "playwright_exited": 0,
        "captures": 0,
        "seeks": 0,
        "abort_waiting": False,
        "proc": None,
    }
    jpg = b"jpg"

    class FakeTimeout(Exception):
        pass

    class FakeTransport:
        @property
        def _proc(self) -> Any:
            return state["proc"]

    class FakeConnection:
        _transport = FakeTransport()

    class FakeCDP:
        async def send(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
            state["captures"] += 1
            if capture_stuck:
                await asyncio.Event().wait()
            return {"data": base64.b64encode(jpg).decode("ascii")}

    class FakeContext:
        async def new_cdp_session(self, page: Any) -> FakeCDP:
            return FakeCDP()

    class FakePage:
        context = FakeContext()

        def on(self, event: str, handler: Any) -> None:
            return None

        async def goto(self, uri: str, **kwargs: Any) -> None:
            return None

        async def wait_for_function(self, expression: str, **kwargs: Any) -> None:
            return None

        async def evaluate(self, script: str, arg: Any = None) -> Any:
            if script == render.STATIC_RUNS_JS:
                total = int(arg[0])
                return {"runs": runs, "widths": [0] * total}
            if script == render.BAR_GEOMETRY_JS:
                return {"color": "rgb(1, 2, 3)", "y": 0, "h": 6, "w": 8}
            if script == "window.lint || []":
                return []
            if script.startswith("seek("):
                state["seeks"] += 1
                if seek_waits_for_driver:
                    try:
                        await asyncio.Event().wait()
                    except asyncio.CancelledError:
                        state["abort_waiting"] = True
                        await state["proc"].wait()
                        raise
                return None
            if "code boxes" in script:
                return []
            return []

        async def screenshot(self, path: str) -> None:
            Path(path).write_bytes(b"png")

    class FakeBrowser:
        async def new_page(self, **kwargs: Any) -> FakePage:
            return FakePage()

        async def close(self) -> None:
            state["browsers_closed"] += 1
            if close_error is not None:
                raise close_error
            if close_waits_for_driver:
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    await state["proc"].wait()
                    raise

    class FakeChromium:
        async def launch(self, **kwargs: Any) -> FakeBrowser:
            return FakeBrowser()

    class FakePlaywright:
        chromium = FakeChromium()
        _connection = FakeConnection()

        async def __aenter__(self) -> FakePlaywright:
            return self

        async def __aexit__(self, *exc: object) -> None:
            state["playwright_exited"] += 1
            if teardown_error is not None:
                raise teardown_error
            proc = state["proc"]
            if teardown_waits_for_driver and proc is not None:
                await proc.wait()

    module = types.ModuleType("playwright.async_api")
    module.async_playwright = lambda: FakePlaywright()  # type: ignore[attr-defined]
    module.TimeoutError = FakeTimeout  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright.async_api", module)
    return state


def _record(out: Path, narration: Path) -> Any:
    return render._record_async(
        {"scenes": []},
        out,
        narration,
        1 / render.FPS,
        Path("/fake/player.html").as_uri(),
        False,
    )


def test_stopped_driver_cancellation_and_exit_are_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "0.3")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(
        monkeypatch,
        runs=[[0, 0]],
        seek_waits_for_driver=True,
        close_waits_for_driver=True,
    )
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.stdin.buffer.read()") as pidfile:

        async def run() -> None:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            state["proc"] = proc
            task = asyncio.create_task(_record(out, tmp_path / "narration.wav"))
            started = time.monotonic()
            try:
                done, _ = await asyncio.wait({task}, timeout=2.0)
                assert task in done, "render stayed stuck while the driver was stopped"
                elapsed = time.monotonic() - started
                with pytest.raises(render.RenderError, match="stalled"):
                    task.result()
                assert elapsed < 1.5
                assert state["abort_waiting"] is True
                assert state["playwright_exited"] == 1
                assert proc.returncode is not None, "owned driver was not reaped"
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        asyncio.run(run())
        assert not _pid_alive(pidfile)


def test_ffmpeg_exit_fails_while_capture_is_stuck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "5.0")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(monkeypatch, runs=[[0, 0]], capture_stuck=True)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.exit(3)") as pidfile:

        async def run() -> None:
            task = asyncio.create_task(_record(out, tmp_path / "narration.wav"))
            started = time.monotonic()
            try:
                done, _ = await asyncio.wait({task}, timeout=1.5)
                assert task in done, "render waited for the capture timeout after ffmpeg exited"
                elapsed = time.monotonic() - started
                with pytest.raises(render.RenderError, match="ffmpeg failed while encoding"):
                    task.result()
                assert elapsed < 1.0
                assert state["playwright_exited"] == 1
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        asyncio.run(run())
        assert not _pid_alive(pidfile)


def test_normal_ffmpeg_eof_still_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "2.0")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(monkeypatch, runs=[[0, 0]])
    out = tmp_path / "out"
    out.mkdir()
    count = tmp_path / "ffmpeg.count"
    body = f"data = sys.stdin.buffer.read()\nopen({str(count)!r}, 'w').write(str(len(data)))"
    with _fake_ffmpeg(monkeypatch, tmp_path, body) as pidfile:

        async def run() -> list[str]:
            return await asyncio.wait_for(_record(out, tmp_path / "narration.wav"), timeout=2.0)

        warnings = asyncio.run(run())
        assert warnings == []
        assert count.read_text() == "3"
        assert state["browsers_closed"] == 1
        assert state["playwright_exited"] == 1
        assert not _pid_alive(pidfile)


def test_premature_zero_exit_fails_when_pipeline_tasks_finish_together(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "2.0")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(monkeypatch, runs=[[0, 0]])
    real_wait = asyncio.wait

    async def coalesced_wait(
        fs: set[asyncio.Task[Any]],
        *,
        timeout: float | None = None,
        return_when: str = asyncio.ALL_COMPLETED,
    ) -> tuple[set[asyncio.Task[Any]], set[asyncio.Task[Any]]]:
        # asyncio.wait(FIRST_COMPLETED) can return several tasks that finished
        # before the loop resumed. Coalesce the pipeline batch deterministically.
        if len(fs) == 3 and return_when == asyncio.FIRST_COMPLETED:
            return_when = asyncio.ALL_COMPLETED
        return await real_wait(fs, timeout=timeout, return_when=return_when)

    monkeypatch.setattr(asyncio, "wait", coalesced_wait)
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.stdin.buffer.read(3)\nsys.exit(0)") as pidfile:

        async def run() -> list[str]:
            return await asyncio.wait_for(_record(out, tmp_path / "narration.wav"), timeout=2.0)

        with pytest.raises(render.RenderError, match="ffmpeg"):
            asyncio.run(run())
    assert not _pid_alive(pidfile)
    assert state["browsers_closed"] == 1
    assert state["playwright_exited"] == 1


def test_manager_teardown_error_fails_and_reaps_only_owned_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(
        monkeypatch,
        runs=[[0, 0]],
        teardown_error=RuntimeError("manager teardown failed"),
    )
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.stdin.buffer.read()") as pidfile:

        async def run() -> None:
            owned = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            decoy = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            state["proc"] = owned
            try:
                started = time.monotonic()
                with pytest.raises(render.RenderError, match="manager teardown failed"):
                    await asyncio.wait_for(_record(out, tmp_path / "narration.wav"), timeout=2.0)
                assert time.monotonic() - started < 2.0
                assert owned.returncode is not None, "owned driver was not reaped"
                assert decoy.returncode is None, "unowned process was terminated"
                assert state["browsers_closed"] == 1
                assert state["playwright_exited"] == 1
            finally:
                for proc in (owned, decoy):
                    if proc.returncode is None:
                        proc.kill()
                    await proc.wait()

        asyncio.run(run())
    assert not _pid_alive(pidfile)


def test_primary_render_error_survives_teardown_error_and_reaps_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(
        monkeypatch,
        runs=[[0, 0]],
        teardown_error=RuntimeError("manager teardown failed"),
    )
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.exit(3)") as pidfile:

        async def run() -> None:
            owned = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            decoy = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            state["proc"] = owned
            try:
                with pytest.raises(render.RenderError, match="ffmpeg failed while encoding") as exc:
                    await asyncio.wait_for(_record(out, tmp_path / "narration.wav"), timeout=2.0)
                assert "teardown" not in str(exc.value)
                assert owned.returncode is not None, "owned driver was not reaped"
                assert decoy.returncode is None, "unowned process was terminated"
                assert state["playwright_exited"] == 1
            finally:
                for proc in (owned, decoy):
                    if proc.returncode is None:
                        proc.kill()
                    await proc.wait()

        asyncio.run(run())
    assert not _pid_alive(pidfile)


def test_browser_close_error_fails_and_reaps_only_owned_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EXPLICO_RENDER_STALL_TIMEOUT", "1.0")
    monkeypatch.setenv("EXPLICO_RENDER_WORKERS", "1")
    state = _install_fake_playwright(
        monkeypatch,
        runs=[[0, 0]],
        close_error=RuntimeError("browser close failed"),
        teardown_waits_for_driver=False,
    )
    out = tmp_path / "out"
    out.mkdir()
    with _fake_ffmpeg(monkeypatch, tmp_path, "sys.stdin.buffer.read()") as pidfile:

        async def run() -> None:
            owned = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            decoy = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            state["proc"] = owned
            try:
                started = time.monotonic()
                with pytest.raises(render.RenderError, match="browser close failed"):
                    await asyncio.wait_for(_record(out, tmp_path / "narration.wav"), timeout=2.0)
                assert time.monotonic() - started < 2.0
                assert owned.returncode is not None, "owned driver was not reaped"
                assert decoy.returncode is None, "unowned process was terminated"
                assert state["browsers_closed"] == 1
                assert state["playwright_exited"] == 1
            finally:
                for proc in (owned, decoy):
                    if proc.returncode is None:
                        proc.kill()
                    await proc.wait()

        asyncio.run(run())
    assert not _pid_alive(pidfile)
