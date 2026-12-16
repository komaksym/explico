"""Compare encoded media with the fitted timeline and the original mix."""

from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

FPS = 30
SAMPLE_RATE = 48_000
AAC_FRAME = 1024


def verify_media(video: Path, narration: Path, duration: float) -> None:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Missing or invalid planned video duration")
    if not narration.is_file():
        raise ValueError("Missing input narration.wav")
    try:
        tracks = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-count_frames",
                    "-show_entries",
                    "stream=codec_type,nb_read_frames,start_time,duration",
                    "-of",
                    "json",
                    str(video),
                ]
            )
        )["streams"]
        picture = next(s for s in tracks if s["codec_type"] == "video")
        audio = next(s for s in tracks if s["codec_type"] == "audio")
        frames = int(picture["nb_read_frames"])
        if abs(frames - duration * FPS) > 1:
            raise ValueError(f"Decoded {frames} frames, planned {round(duration * FPS)}")
        for track in (picture, audio):
            if (
                abs(float(track["start_time"])) > 1 / FPS
                or abs(float(track["duration"]) - duration) > 1 / FPS
            ):
                raise ValueError(f"{track['codec_type']} timing differs from the planned timeline")
        with wave.open(str(narration), "rb") as wav:
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (SAMPLE_RATE, 1, 2):
                raise ValueError("Expected 48 kHz mono PCM16 narration.wav")
            original = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        decoded = np.frombuffer(
            subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-xerror",
                    "-i",
                    str(video),
                    "-map",
                    "0:a:0",
                    "-ac",
                    "1",
                    "-ar",
                    str(SAMPLE_RATE),
                    "-f",
                    "s16le",
                    "-",
                ]
            ),
            dtype="<i2",
        )
    except (
        OSError,
        EOFError,
        wave.Error,
        StopIteration,
        KeyError,
        subprocess.CalledProcessError,
    ) as error:
        raise ValueError("Could not decode video.mp4 and narration.wav") from error

    if abs(len(original) / SAMPLE_RATE - duration) > 0.001:
        raise ValueError("Input narration.wav length differs from the planned timeline")
    if abs(len(decoded) - len(original)) > AAC_FRAME:
        raise ValueError("Decoded audio length differs from narration.wav beyond AAC padding")
    length = min(len(original), len(decoded))
    for start in range(0, length, SAMPLE_RATE):
        end = min(start + SAMPLE_RATE, length)
        reference = original[start:end].astype(np.float32)
        error_power = np.mean(np.square(decoded[start:end] - reference))
        if error_power > max(32**2, 0.25 * np.mean(np.square(reference))):
            raise ValueError(f"Decoded audio differs from narration.wav at {start // SAMPLE_RATE}s")
