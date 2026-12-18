"""Voice backends for the explainer: Kokoro, macOS say, or a silent estimate.

Kokoro is a lazy import behind the `voice` extra and never loads unless the
kokoro backend synthesizes. `none` measures nothing and imports nothing.
"""

from __future__ import annotations

import array
import importlib.util
import os
import subprocess
import sys
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Characters per second of Kokoro af_heart narration, measured from
# prototypes/explainer/out/mdp12-baseline/ (680 caption characters over
# 47.93 s of sentence audio; per-sentence range 12.9-15.7, median 14.2).
NONE_CHARS_PER_SEC = 14.2

SAY = "/usr/bin/say"
KOKORO_INSTALL_HINT = (
    "Review downloads before running `uv sync --extra video --extra voice` and "
    "`.venv/bin/python -m spacy download en_core_web_sm`. "
    "First synthesis may still download model weights."
)


class VoiceError(RuntimeError):
    """A voice backend that cannot run, worded for the person running the CLI."""


def probe_seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return float(w.getnframes() / w.getframerate())


def _pcm16(value: float) -> int:
    return max(-32768, min(32767, round(max(-1.0, min(1.0, value)) * 32767.0)))


def _flatten_samples(values: Any) -> list[float]:
    out: list[float] = []
    for value in values:
        if isinstance(value, (list, tuple)):
            out.extend(_flatten_samples(value))
        else:
            out.append(float(value))
    return out


def _write_resampled_wav(wav: Path, samples: Any) -> None:
    """Upsample 24 kHz Kokoro audio 2x into a 48 kHz mono PCM16 WAV."""
    if hasattr(samples, "dtype"):
        import numpy as np

        audio = np.asarray(samples, dtype=np.float32).reshape(-1)
        up = np.empty(audio.size * 2, dtype=np.float32)
        up[0::2] = audio
        up[1::2] = 0.5 * (audio + np.concatenate((audio[1:], audio[-1:])))
        pcm = np.rint(np.clip(up, -1.0, 1.0) * 32767.0).astype("<i2")
        frames = pcm.tobytes()
    else:
        values = _flatten_samples(samples)
        pcm_out = array.array("h")
        for index, value in enumerate(values):
            following = values[index + 1] if index + 1 < len(values) else value
            pcm_out.append(_pcm16(value))
            pcm_out.append(_pcm16(0.5 * (value + following)))
        frames = pcm_out.tobytes()
    with wave.open(str(wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(48000)
        out.writeframes(frames)


_PIPELINES: dict[tuple[Any, str, str], Any] = {}


def _enable_offline_cache(voice: str) -> bool:
    """Use a complete local HF cache without revalidating it over the network."""
    if (
        os.environ.get("HF_HUB_OFFLINE") is not None
        or os.environ.get("TRANSFORMERS_OFFLINE") is not None
    ):
        return False
    cache = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    if not cache:
        home = os.environ.get("HF_HOME") or str(
            Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "huggingface"
        )
        cache = str(Path(home) / "hub")
    snapshots = Path(cache) / "models--hexgrad--Kokoro-82M" / "snapshots"
    needed = ("config.json", "kokoro-v1_0.pth", f"voices/{voice}.pt")
    if not any(all((snap / name).is_file() for name in needed) for snap in snapshots.glob("*")):
        return False
    os.environ["HF_HUB_OFFLINE"] = "1"
    return True


def _bound_torch_threads() -> None:
    if os.environ.get("PYTEST_XDIST_WORKER"):
        torch: Any = sys.modules.get("torch")
        if torch is not None:
            count = int(os.environ.get("EXPLICO_TORCH_THREADS") or min(8, os.cpu_count() or 2))
            torch.set_num_threads(max(1, count))


def loudness(wav: Path) -> list[bool]:
    """Per 5 ms window, whether the clip is louder than -40 dBFS."""
    with wave.open(str(wav)) as w:
        rate, pcm = w.getframerate(), array.array("h", w.readframes(w.getnframes()))
    win = rate // 200
    return [max(map(abs, pcm[n : n + win])) > 328 for n in range(0, len(pcm), win)]


def audible(wav: Path) -> tuple[float, float]:
    loud = [i for i, x in enumerate(loudness(wav)) if x]
    return (loud[0] * 0.005, (loud[-1] + 1) * 0.005) if loud else (0.0, 0.0)


def pauses(wav: Path) -> list[tuple[float, float]]:
    runs, start = [], None
    for i, x in enumerate(loudness(wav) + [True]):
        if not x and start is None:
            start = i
        if x and start is not None:
            runs.append((start * 0.005, i * 0.005))
            start = None
    return runs


def estimate_seconds(text: str) -> float:
    return max(len(text) / NONE_CHARS_PER_SEC, 0.2)


@dataclass
class Backend:
    name: str
    has_audio: bool

    def synth(self, text: str, wav: Path) -> float:
        """Write narration audio, return its duration. `none` writes nothing."""
        raise NotImplementedError


@dataclass
class KokoroBackend(Backend):
    voice: str = "af_heart"

    def __init__(self, voice: str = "af_heart") -> None:
        super().__init__("kokoro", True)
        self.voice = voice

    def _pipeline(self) -> Any:
        """The shared KPipeline, built once per language and repo."""
        previous_offline = os.environ.get("HF_HUB_OFFLINE")
        constants = sys.modules.get("huggingface_hub.constants")
        previous_constant = (
            bool(getattr(constants, "HF_HUB_OFFLINE", False)) if constants is not None else False
        )
        offline = _enable_offline_cache(self.voice)
        try:
            from kokoro import KPipeline  # type: ignore

            if offline:
                constants = sys.modules.get("huggingface_hub.constants")
                if constants is not None:
                    constants.HF_HUB_OFFLINE = True  # type: ignore[attr-defined]
            lang_code, repo_id = self.voice[0], "hexgrad/Kokoro-82M"
            key = (KPipeline, lang_code, repo_id)
            pipe = _PIPELINES.get(key)
            if pipe is None:
                if Path("/opt/homebrew/share/espeak-ng-data").exists():
                    os.environ.setdefault("ESPEAK_DATA_PATH", "/opt/homebrew/share/espeak-ng-data")
                if Path("/opt/homebrew/lib/libespeak-ng.dylib").exists():
                    os.environ.setdefault(
                        "PHONEMIZER_ESPEAK_LIBRARY", "/opt/homebrew/lib/libespeak-ng.dylib"
                    )
                _bound_torch_threads()
                pipe = KPipeline(lang_code=lang_code, repo_id=repo_id)
                _PIPELINES[key] = pipe
            return pipe
        finally:
            if offline:
                if previous_offline is None:
                    os.environ.pop("HF_HUB_OFFLINE", None)
                else:
                    os.environ["HF_HUB_OFFLINE"] = previous_offline
                constants = sys.modules.get("huggingface_hub.constants")
                if constants is not None:
                    constants.HF_HUB_OFFLINE = previous_constant  # type: ignore[attr-defined]

    def synth(self, text: str, wav: Path) -> float:
        import numpy as np

        pipe = self._pipeline()
        samples = np.concatenate([r.audio.numpy() for r in pipe(text, voice=self.voice)])
        _write_resampled_wav(wav, samples)
        return probe_seconds(wav)


@dataclass
class SayBackend(Backend):
    def __init__(self) -> None:
        super().__init__("say", True)

    def synth(self, text: str, wav: Path) -> float:
        if not Path(SAY).exists():
            raise VoiceError(f"{SAY} is not on this machine, so --voice say cannot run.")
        aiff = wav.with_suffix(".aiff")
        subprocess.run([SAY, "-o", str(aiff), text], check=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(aiff), "-ar", "48000", "-ac", "1", str(wav)],
            check=True,
        )
        return probe_seconds(wav)


@dataclass
class NoneBackend(Backend):
    def __init__(self) -> None:
        super().__init__("none", False)

    def synth(self, text: str, wav: Path) -> float:
        return estimate_seconds(text)


def available(name: str) -> bool:
    if name == "kokoro":
        # Kokoro synthesizes offline only when its modules and its spaCy model
        # package are installed: without the model its text front end downloads
        # it on first use. find_spec answers without importing torch or spaCy.
        try:
            return all(
                importlib.util.find_spec(module) is not None
                for module in ("kokoro", "soundfile", "en_core_web_sm")
            )
        except (ImportError, ModuleNotFoundError, ValueError):
            return False
    if name == "say":
        return Path(SAY).exists()
    if name == "none":
        return True
    raise VoiceError(f"unknown voice {name!r}; choose kokoro, say or none")


def select(name: str = "auto") -> Backend:
    """The named backend, or the first one that works: kokoro, say, none."""
    if name != "auto":
        if not available(name):
            if name == "kokoro":
                raise VoiceError(
                    f"Kokoro or its dependencies are unavailable. {KOKORO_INSTALL_HINT}"
                )
            raise VoiceError(f"--voice {name} is not available on this machine.")
        makers: dict[str, Callable[[], Backend]] = {
            "kokoro": KokoroBackend,
            "say": SayBackend,
            "none": NoneBackend,
        }
        return makers[name]()
    for candidate in ("kokoro", "say", "none"):
        if available(candidate):
            if candidate != "kokoro":
                print(
                    f"--voice auto selected {candidate} (Kokoro or its dependencies are "
                    f"unavailable). {KOKORO_INSTALL_HINT}",
                    file=sys.stderr,
                )
            return select(candidate)
    raise VoiceError("no voice backend works, not even the silent estimate")
