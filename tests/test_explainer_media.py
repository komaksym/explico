"""Media verification failures: bound stuck tools and reject mismatched output."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any

import pytest

from explico.explainer import media
from explico.explainer.media import FPS, SAMPLE_RATE, verify_media

ROOT = Path(__file__).resolve().parents[1]


def _require_posix() -> None:
    if os.name != "posix":
        pytest.skip("POSIX-only fake tool scripts and process signals")


def _tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        pytest.fail(f"{name} is required for media verification tests")
    return path


def _write_wav(path: Path, duration: float = 1.0) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setframerate(SAMPLE_RATE)
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.writeframes(b"\0\0" * round(SAMPLE_RATE * duration))


def _encode_video(video: Path, narration: Path, seconds: float) -> None:
    subprocess.run(
        [
            _tool("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=black:s=160x90:r={FPS}:d={seconds}",
            "-i",
            str(narration),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-t",
            str(seconds),
            "-movflags",
            "+faststart",
            str(video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def _write_script(path: Path, body: str) -> None:
    _require_posix()
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def _assert_process_gone(pid: int) -> None:
    _require_posix()
    deadline = time.monotonic() + 2
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        if time.monotonic() > deadline:
            pytest.fail(f"timed-out process {pid} is still alive")
        time.sleep(0.01)


def _probe_json(duration: float = 1.0) -> str:
    streams = [
        {
            "codec_type": "video",
            "nb_read_frames": str(round(duration * FPS)),
            "start_time": "0.0",
            "duration": str(duration),
        },
        {
            "codec_type": "audio",
            "start_time": "0.0",
            "duration": str(duration),
        },
    ]
    return json.dumps({"streams": streams})


def test_verify_media_accepts_real_encoded_video_and_narration(tmp_path: Path) -> None:
    narration = tmp_path / "narration.wav"
    _write_wav(narration)
    video = tmp_path / "video.mp4"
    _encode_video(video, narration, 1.0)

    verify_media(video, narration, 1.0)


def test_verify_media_rejects_decoded_frame_count_mismatch(tmp_path: Path) -> None:
    narration = tmp_path / "narration.wav"
    _write_wav(narration)
    video = tmp_path / "video.mp4"
    _encode_video(video, narration, 0.5)

    with pytest.raises(ValueError, match=r"Decoded 15 frames, planned 30"):
        verify_media(video, narration, 1.0)


def test_verify_media_runs_tools_noninteractively_even_with_open_stdin(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_script(
        bin_dir / "ffprobe",
        f"#!{sys.executable}\nimport sys\nsys.stdin.read()\nsys.stdout.write({_probe_json()!r})\n",
    )
    _write_script(
        bin_dir / "ffmpeg",
        f"#!{sys.executable}\n"
        "import sys\n"
        "assert '-nostdin' in sys.argv[1:], sys.argv\n"
        "sys.stdin.read()\n"
        'sys.stdout.buffer.write(b"\\0\\0" * 48000)\n',
    )
    narration = tmp_path / "narration.wav"
    _write_wav(narration)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"placeholder")
    code = (
        "from pathlib import Path\n"
        "from explico.explainer.media import verify_media\n"
        f"verify_media(Path({str(video)!r}), Path({str(narration)!r}), 1.0)\n"
    )
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT / "src"), *([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])]
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
    )
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        pytest.fail("verify_media blocked on an open stdin pipe")
    finally:
        if proc.stdin is not None:
            proc.stdin.close()
    stderr = proc.stderr.read().decode() if proc.stderr is not None else ""
    if proc.returncode != 0:
        pytest.fail(f"verify_media failed with open stdin: {stderr}")


def test_hanging_ffprobe_times_out_with_probe_stage_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    pidfile = tmp_path / "ffprobe.pid"
    _write_script(
        bin_dir / "ffprobe",
        f'#!/bin/sh\necho $$ > "{pidfile}"\nexec sleep 30\n',
    )
    _write_script(bin_dir / "ffmpeg", "#!/bin/sh\nexit 99\n")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(media, "PROCESS_TIMEOUT_BASE_SECONDS", 2.0)
    monkeypatch.setattr(media, "PROCESS_TIMEOUT_PER_SECOND", 0.0)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"placeholder")
    narration = tmp_path / "narration.wav"
    narration.write_bytes(b"placeholder")

    started = time.monotonic()
    with pytest.raises(ValueError, match=r"Timed out inspecting video\.mp4 with ffprobe"):
        verify_media(video, narration, 1.0)

    assert time.monotonic() - started < 6
    _assert_process_gone(int(pidfile.read_text(encoding="utf-8")))


def test_hanging_ffmpeg_times_out_with_audio_decode_stage_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    pidfile = tmp_path / "ffmpeg.pid"
    _write_script(
        bin_dir / "ffprobe",
        f"#!/bin/sh\nprintf '%s' '{_probe_json()}'\n",
    )
    _write_script(
        bin_dir / "ffmpeg",
        f'#!/bin/sh\necho $$ > "{pidfile}"\nexec sleep 30\n',
    )
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(media, "PROCESS_TIMEOUT_BASE_SECONDS", 2.0)
    monkeypatch.setattr(media, "PROCESS_TIMEOUT_PER_SECOND", 0.0)
    narration = tmp_path / "narration.wav"
    _write_wav(narration)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"placeholder")

    started = time.monotonic()
    with pytest.raises(ValueError, match=r"Timed out decoding audio from video\.mp4 with ffmpeg"):
        verify_media(video, narration, 1.0)

    assert time.monotonic() - started < 6
    _assert_process_gone(int(pidfile.read_text(encoding="utf-8")))


def test_verify_media_timeouts_scale_with_duration_without_hard_cap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recorded: list[tuple[list[str], dict[str, Any]]] = []
    durations = [1.0]
    ffmpeg_calls = 0

    def fake_check_output(args: list[str], **kwargs: Any) -> bytes:
        nonlocal ffmpeg_calls
        recorded.append((args, kwargs))
        if args[0] == "ffprobe":
            return _probe_json(durations[0]).encode()
        ffmpeg_calls += 1
        return b"\0\0" * SAMPLE_RATE if ffmpeg_calls == 1 else b""

    monkeypatch.setattr(subprocess, "check_output", fake_check_output)
    narration = tmp_path / "narration.wav"
    _write_wav(narration)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"placeholder")

    verify_media(video, narration, 1.0)

    durations[0] = 7200.0
    with pytest.raises(ValueError, match="narration"):
        verify_media(video, narration, 7200.0)

    assert len(recorded) == 4
    for _args, kwargs in recorded:
        assert kwargs["stdin"] is subprocess.DEVNULL
        assert kwargs["timeout"] is not None
    assert any("-nostdin" in args for args, _ in recorded if args[0] == "ffmpeg")
    short_probe = float(recorded[0][1]["timeout"])
    long_probe = float(recorded[2][1]["timeout"])
    assert short_probe > 0
    assert long_probe > short_probe
    assert long_probe >= 7200.0
