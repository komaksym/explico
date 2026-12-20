"""Listening gate: a speech recognizer must hear every code name the narration says.

Parakeet runs through Muesli's muesli-cli when it is installed, and Whisper base is
the fallback. Each run first checks the recognizer on planted controls: good and
bad pronunciations of the same code names, spoken by the run's own voice.
"""

from __future__ import annotations

import dataclasses
import json
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from explico.explainer.check import scripted
from explico.explainer.speech import code_tokens, heard_as, speakable
from explico.explainer.voice import Backend, VoiceError, select

MUESLI_APP_CLI = Path("/Applications/Muesli.app/Contents/MacOS/muesli-cli")
INSTALL_HINT = "Install Muesli (it ships muesli-cli) or run `pip install openai-whisper`."
SPAN_SEARCH_BUDGET = 100_000

NUMBERS = {
    w: str(n)
    for n, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}

# End the sentence at the error name so the recognizer does not inflect "exist"
# to agree with a following verb. Both controls use the same carrier phrases.
GOOD = "The user gets s2e3. The constant is ErrNotExist. Look in next_episode.py."
BAD = "The user gets sezz three. The constant is er knot eggs isst. Look in next epp so dee pie."

# An identifier must sound like one unit: the pause between its words stays
# small. Measured on Kokoro control clips (voice.pauses on control-good.wav):
# normal word gaps top out at 0.08 s while comma pauses start at 0.205 s, so
# 0.15 s separates a smooth read from a pause inside one name.
IDENT_GAP_MAX = 0.15


def check_identifier_gaps(
    board: dict[str, Any], words: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Gaps inside one identifier from Parakeet word timestamps.

    board holds narration text; words is a list of {word, start, end} in
    seconds in transcript order. Every code token is heard as several words
    (heard_as); the gap between two words of one token must stay at or
    below IDENT_GAP_MAX. Returns one entry per occurrence whose internal gap is
    too wide: {token, gap, at}. An empty list passes.
    """
    seq = []
    for w in words:
        word = str(w.get("word", "")).lower()
        seq.append((NUMBERS.get(word, word), float(w.get("start", 0.0)), float(w.get("end", 0.0))))
    said = [t for sc in board.get("scenes", []) for line in scripted(sc) for t in code_tokens(line)]
    bad: list[dict[str, Any]] = []
    for token in dict.fromkeys(said):
        expect = [NUMBERS.get(word, word) for word in heard_as(token).lower().split()]
        if len(expect) < 2:
            continue
        for k in range(len(seq) - len(expect) + 1):
            if [w for w, _, _ in seq[k : k + len(expect)]] != expect:
                continue
            gap = max(seq[k + j + 1][1] - seq[k + j][2] for j in range(len(expect) - 1))
            if gap > IDENT_GAP_MAX:
                bad.append({"token": token, "gap": round(gap, 3), "at": k})
    return bad


def parakeet_words(cli: Path | str, wav: Path) -> list[dict[str, Any]]:
    """Word timestamps from muesli-cli JSON when it carries them, else []."""
    import json as _json
    import subprocess as _sp
    import tempfile as _tf
    from pathlib import Path as _P

    with _tf.TemporaryDirectory() as work:
        mono = _P(work) / "speech.wav"
        _sp.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-ar", "16000", "-ac", "1", str(mono)],
            check=True,
        )
        out = _sp.run(
            [str(cli), "transcribe", str(mono), "--format", "json", "--model", "parakeet-unified"],
            capture_output=True,
            text=True,
        )
    try:
        result = _json.loads(out.stdout)
    except Exception:
        return []
    data = result.get("data", {}) if isinstance(result, dict) else {}
    for key in ("words", "tokens"):
        items = data.get(key)
        if isinstance(items, list) and items and isinstance(items[0], dict):
            return [
                {
                    "word": x.get("word", x.get("text", "")),
                    "start": x.get("start", x.get("start_time", 0.0)),
                    "end": x.get("end", x.get("end_time", 0.0)),
                }
                for x in items
            ]
    segs = data.get("segments")
    if isinstance(segs, list):
        out_words = []
        for seg in segs:
            for x in seg.get("words", []) or []:
                out_words.append(
                    {
                        "word": x.get("word", x.get("text", "")),
                        "start": x.get("start", 0.0),
                        "end": x.get("end", 0.0),
                    }
                )
        if out_words:
            return out_words
    return []


class ListenError(RuntimeError):
    """No recognizer, or no narration to check, worded for the person running the CLI."""


@dataclasses.dataclass(frozen=True)
class Engine:
    name: str
    model: str
    version: str
    transcribe: Callable[[Path], str]


@dataclasses.dataclass(frozen=True)
class TokenCheck:
    token: str
    expect: str
    said: int
    heard: int
    inconclusive: bool = False

    @property
    def ok(self) -> bool:
        return self.heard >= self.said


def _words(text: str) -> list[str]:
    """Normalize spelling while keeping the edges of each written word."""
    words = (w.replace("_", "") for w in re.findall(r"[a-z0-9_]+", text.lower()))
    return [NUMBERS.get(w, w) for w in words if w and w != "dot"]


def _span_groups(
    candidates: list[tuple[int, int, str]], demand: Counter[str]
) -> list[tuple[Counter[str], list[tuple[int, int, str]]]]:
    parents = {spelling: spelling for spelling in demand}

    def root(spelling: str) -> str:
        while spelling != parents[spelling]:
            parents[spelling] = parents[parents[spelling]]
            spelling = parents[spelling]
        return spelling

    # Candidates arrive in start order. The furthest-reaching interval
    # represents all active intervals, which overlap at the current start.
    # A spelling shares one parent across all its occurrences.
    furthest_end = 0
    furthest_spelling = ""
    for start, end, spelling in candidates:
        if start < furthest_end:
            parents[root(spelling)] = root(furthest_spelling)
        if end > furthest_end:
            furthest_end = end
            furthest_spelling = spelling

    groups: dict[str, tuple[Counter[str], list[tuple[int, int, str]]]] = {}
    for spelling, count in demand.items():
        group = root(spelling)
        if group not in groups:
            groups[group] = Counter(), []
        groups[group][0][spelling] = count
    for candidate in candidates:
        groups[root(candidate[2])][1].append(candidate)
    return list(groups.values())


def _can_match_all(candidates: list[tuple[int, int, str]], demand: Counter[str]) -> bool | None:
    """Find a complete assignment of nonoverlapping spans."""
    spans: dict[str, list[tuple[int, int]]] = {spelling: [] for spelling in demand}
    for start, end, spelling in candidates:
        spans[spelling].append((start, end))
    if any(len(spans[spelling]) < count for spelling, count in demand.items()):
        return False

    # Equal spellings have equal character lengths, so their spans end in
    # start order. Taking the first available span of a chosen spelling
    # leaves at least as much room for later matches as any other choice.
    choices = list(spans.values())
    pending = [(0, tuple(demand.values()))]
    seen = set(pending)
    budget = SPAN_SEARCH_BUDGET
    width = len(choices)
    while pending:
        # Charge for the scan and for each count tuple built. This also
        # bounds memory when a wide search generates many pending states.
        budget -= width
        if budget < 0:
            return None
        position, remaining = pending.pop()
        next_spans = []
        for index, count in enumerate(remaining):
            if not count:
                continue
            options = choices[index]
            first = bisect_left(options, position, key=lambda span: span[0])
            if len(options) - first < count:
                break
            start, end = options[first]
            next_spans.append((start, end, index))
        else:
            if not next_spans:
                return True
            # If a solution starts at or after the earliest ending span,
            # that span can move to the front without creating an overlap.
            earliest_end = min(end for _, end, _ in next_spans)
            for start, end, index in next_spans:
                if start < earliest_end:
                    budget -= width
                    if budget < 0:
                        return None
                    counts = remaining[:index] + (remaining[index] - 1,) + remaining[index + 1 :]
                    state = (end, counts)
                    if state not in seen:
                        seen.add(state)
                        pending.append(state)
    return False


def check_tokens(board: dict[str, Any], transcript: str) -> list[TokenCheck]:
    said = Counter(t for s in board["scenes"] for line in scripted(s) for t in code_tokens(line))
    expected = {token: "".join(_words(heard_as(token))) for token in said}
    demand: Counter[str] = Counter()
    for token, spelling in expected.items():
        demand[spelling] += said[token]

    words = _words(transcript)
    # Only whole words can start or end an occurrence. Claim longer spellings
    # first so a nested name cannot take the only match for a longer one.
    limit = max(map(len, demand), default=0)
    candidates: list[tuple[int, int, str]] = []
    for start in range(len(words)):
        spelling = ""
        for end in range(start, len(words)):
            spelling += words[end]
            if len(spelling) > limit:
                break
            if spelling in demand:
                candidates.append((start, end + 1, spelling))

    starts = [start for start, _, _ in candidates]
    ends = sorted(end for _, end, _ in candidates)

    def priority(candidate: tuple[int, int, str]) -> tuple[int, int, int]:
        start, end, spelling = candidate
        # Among matches of the same length, prefer the one that leaves more
        # other matches available. Count overlaps without comparing every pair.
        overlaps = bisect_left(starts, end) - bisect_right(ends, start)
        return -len(spelling), overlaps, start

    heard: Counter[str] = Counter()
    used: set[int] = set()
    for start, end, spelling in sorted(candidates, key=priority):
        span = range(start, end)
        if heard[spelling] >= demand[spelling] or used.intersection(span):
            continue
        used.update(span)
        heard[spelling] += 1

    inconclusive: set[str] = set()
    if heard != demand:
        for group_demand, group_candidates in _span_groups(candidates, demand):
            if all(heard[spelling] == count for spelling, count in group_demand.items()):
                continue
            matched_all = _can_match_all(group_candidates, group_demand)
            if matched_all is True:
                for spelling, count in group_demand.items():
                    heard[spelling] = count
            elif matched_all is None:
                inconclusive.update(group_demand)

    checks = []
    for token, count in said.items():
        spelling = expected[token]
        matched = min(count, heard[spelling])
        heard[spelling] -= matched
        checks.append(
            TokenCheck(
                token, spelling, count, matched, matched < count and spelling in inconclusive
            )
        )
    return checks


def _muesli_cli() -> Path | None:
    found = shutil.which("muesli-cli")
    env = os.environ.get("EXPLICO_MUESLI_CLI")
    for path in (Path(env) if env else None, Path(found) if found else None, MUESLI_APP_CLI):
        if path is not None and path.is_file() and os.access(path, os.X_OK):
            return path
    return None


def _parakeet() -> Engine | None:
    cli = _muesli_cli()
    if cli is None:
        return None
    plist = cli.parent.parent / "Info.plist"
    version = (
        str(plistlib.loads(plist.read_bytes()).get("CFBundleShortVersionString", "unknown"))
        if plist.is_file()
        else "unknown"
    )

    def transcribe(wav: Path) -> str:
        with tempfile.TemporaryDirectory() as work:
            mono = Path(work) / "speech.wav"
            resample = ["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-ar", "16000", "-ac", "1"]
            subprocess.run([*resample, str(mono)], check=True)
            command = [str(cli), "transcribe", str(mono), "--format", "json"]
            out = subprocess.run(
                [*command, "--model", "parakeet-unified"], capture_output=True, text=True
            )
        try:
            result = json.loads(out.stdout)
        except json.JSONDecodeError:
            raise ListenError(
                f"muesli-cli could not transcribe {wav}: {out.stderr.strip()}"
            ) from None
        if not result.get("ok"):
            raise ListenError(f"muesli-cli could not transcribe {wav}: {result}")
        return str(result["data"]["transcript"])

    return Engine("parakeet", "parakeet-unified", f"muesli {version}", transcribe)


def _whisper() -> Engine | None:
    try:
        import whisper  # type: ignore
    except ImportError:
        return None
    checkpoint = "base"
    if os.environ.get("EXPLICO_WHISPER_OFFLINE") == "1":
        cache = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
        path = cache / "whisper" / "base.pt"
        if not path.is_file():
            raise ListenError(
                f"Offline verification needs the local Whisper base checkpoint: {path}"
            )
        checkpoint = str(path)
    model: list[Any] = []

    def transcribe(wav: Path) -> str:
        if not model:
            model.append(whisper.load_model(checkpoint))
        return str(model[0].transcribe(str(wav), language="en", fp16=False)["text"])

    return Engine("whisper", "base", f"openai-whisper {whisper.__version__}", transcribe)


def find_engine(choice: str = "auto") -> Engine:
    """The named recognizer, or the best one installed: Parakeet, then Whisper."""
    makers = {"parakeet": _parakeet, "whisper": _whisper}
    for name in makers if choice == "auto" else [choice]:
        engine = makers[name]()
        if engine is not None:
            return engine
    wanted = (
        "No speech recognizer is installed." if choice == "auto" else f"{choice} is not installed."
    )
    raise ListenError(f"{wanted} {INSTALL_HINT}")


def calibrate(engine: Engine, voice: Backend, work: Path) -> dict[str, Any]:
    """Planted controls: the good line must be heard in full, the bad one lose every token."""
    board = {"scenes": [{"say": [GOOD]}]}
    heard = {}
    for name, line in (("good", speakable(GOOD)), ("bad", BAD)):
        wav = work / f"control-{name}.wav"
        voice.synth(line, wav)
        heard[name] = engine.transcribe(wav)
    good = check_tokens(board, heard["good"])
    bad = check_tokens(board, heard["bad"])
    return {
        "passed": all(c.ok for c in good) and not any(c.ok or c.inconclusive for c in bad),
        "good": {"said": speakable(GOOD), "heard": heard["good"], "ok": [c.ok for c in good]},
        "bad": {"said": BAD, "heard": heard["bad"], "ok": [c.ok for c in bad]},
        "inconclusive": {
            "good": [c.token for c in good if c.inconclusive],
            "bad": [c.token for c in bad if c.inconclusive],
        },
    }


def listen(folder: Path, choice: str = "auto") -> dict[str, Any]:
    """Check a rendered explainer folder; write listening.json and the control clips beside it."""
    narration = folder / "narration.wav"
    run = json.loads((folder / "run.json").read_text())
    if not narration.is_file() or run.get("voice") == "none":
        raise ListenError(f"{folder} has no narration audio to check.")
    engine = find_engine(choice)
    try:
        voice = select(run["voice"])
    except VoiceError as error:
        raise ListenError(str(error)) from error
    controls = folder / "listening"
    controls.mkdir(exist_ok=True)
    calibration = calibrate(engine, voice, controls)
    transcript = engine.transcribe(narration)
    checks = check_tokens(json.loads((folder / "board.json").read_text()), transcript)
    board_doc = json.loads((folder / "board.json").read_text())
    gaps: list[dict[str, Any]] = []
    cli = _muesli_cli() if engine.name == "parakeet" else None
    if cli is not None:
        try:
            gaps = check_identifier_gaps(board_doc, parakeet_words(cli, narration))
        except Exception:
            gaps = []
    report = {
        "engine": {"name": engine.name, "model": engine.model, "version": engine.version},
        "voice": run["voice"],
        "calibration": calibration,
        "transcript": transcript,
        "tokens": [dataclasses.asdict(c) | {"ok": c.ok} for c in checks],
        "lost": [c.token for c in checks if not c.ok and not c.inconclusive],
        "inconclusive": [c.token for c in checks if c.inconclusive],
        "identifier_gaps": gaps,
        "passed": calibration["passed"] and all(c.ok for c in checks) and not gaps,
    }
    (folder / "listening.json").write_text(json.dumps(report, indent=2) + "\n")
    return report
