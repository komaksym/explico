#!/usr/bin/env python3
"""Verify a PR explainer came from Xplico's own `xplico explain` pipeline.

Requires `run.json`/`board.json` provenance, the three artifacts, the
`stripe-editorial` look, Kokoro narration, a 30.0-120.0s video, and (in System View
mode) zero `diff` scenes. Every active opt-out flag is recorded in the JSON
`waivers` list and needs `--waiver-reason`; `--strict` fails whenever any
waiver is active. Exit 0 prints a JSON PASS summary; exit 1 prints a JSON
FAIL summary naming each failed check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_LOOK = "stripe-editorial"
DEFAULT_VOICE = "kokoro"
DEFAULT_MIN_SECONDS = 30.0
DEFAULT_MAX_SECONDS = 120.0
ARTIFACTS = ("board.json", "video.mp4", "page.html", "infographic.png")
LOOK_RE = re.compile(r"--xplico-look\s*:\s*([A-Za-z0-9_-]+)|data-look\s*=\s*[\"']([^\"']+)[\"']")


@dataclass(frozen=True)
class ProvenanceResult:
    out_dir: str
    status: str
    failures: tuple[str, ...]
    look: str | None = None
    voice: str | None = None
    duration: float | None = None
    duration_source: str | None = None
    check_passed: bool | None = None
    infographic_verdict: str | None = None
    diff_scenes: int | None = None
    system_view: bool = True
    waivers: tuple[str, ...] = ()
    waiver_reason: str | None = None
    strict: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "path": self.out_dir,
            "out_dir": self.out_dir,
            "look": self.look,
            "voice": self.voice,
            "duration": self.duration,
            "duration_source": self.duration_source,
            "check_passed": self.check_passed,
            "infographic_verdict": self.infographic_verdict,
            "diff_scenes": self.diff_scenes,
            "system_view": self.system_view,
            "waivers": list(self.waivers),
            "waiver_reason": self.waiver_reason,
            "strict": self.strict,
            "failures": list(self.failures),
        }


def probe_duration(video: Path) -> float | None:
    """Duration in seconds from ffprobe, or None when ffprobe cannot probe it."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None or not video.is_file():
        return None
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
        return float(data["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        return None


def _run_duration(run: dict[str, Any]) -> float | None:
    for key in ("duration", "duration_seconds"):
        value = run.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _infographic_verdict(run: dict[str, Any]) -> str | None:
    top = run.get("infographic_verdict")
    if isinstance(top, str) and top:
        return top
    info = run.get("infographic")
    if isinstance(info, str):
        return info
    if not isinstance(info, dict):
        return None
    verdict = info.get("verdict")
    if isinstance(verdict, str) and verdict:
        return verdict
    attempts = info.get("attempts")
    if isinstance(attempts, list) and attempts:
        verdicts = [str(a["verdict"]) for a in attempts if isinstance(a, dict) and a.get("verdict")]
        if verdicts:
            return "pass" if "pass" in verdicts else verdicts[0]
    status = info.get("status")
    if isinstance(status, str) and status:
        return "pass" if status == "passed" else status
    return None


def _page_look(page: Path) -> str | None:
    if not page.is_file():
        return None
    match = LOOK_RE.search(page.read_text(encoding="utf-8", errors="replace"))
    if match is None:
        return None
    return match.group(1) or match.group(2) or None


def _load_json(path: Path, failures: list[str]) -> dict[str, Any] | None:
    if not path.is_file():
        failures.append(f"missing {path.name} in {path.parent}; re-render with `xplico explain`")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        failures.append(f"{path.name} is not valid JSON: {error}")
        return None
    if not isinstance(data, dict):
        failures.append(f"{path.name} must contain a JSON object")
        return None
    return data


def verify_provenance(
    out_dir: Path,
    *,
    allow_look: str | None = None,
    allow_voice: str | None = None,
    min_seconds: float = DEFAULT_MIN_SECONDS,
    max_seconds: float = DEFAULT_MAX_SECONDS,
    system_view: bool = True,
    duration_probe: Callable[[Path], float | None] = probe_duration,
    waivers: tuple[str, ...] = (),
    waiver_reason: str | None = None,
    strict: bool = False,
) -> ProvenanceResult:
    failures: list[str] = []
    if waivers and strict:
        failures.append(
            f"strict mode rejects waiver(s): {', '.join(waivers)}; "
            "a standard handoff passes with zero waivers"
        )
    if waivers and not waiver_reason:
        failures.append(f"waiver(s) require --waiver-reason <text>: {', '.join(waivers)}")
    expected_look = allow_look or DEFAULT_LOOK
    expected_voice = allow_voice or DEFAULT_VOICE
    look: str | None = None
    voice: str | None = None
    duration: float | None = None
    duration_source: str | None = None
    check_passed: bool | None = None
    verdict: str | None = None
    diff_scenes: int | None = None

    if not out_dir.is_dir():
        failures.append(f"explainer output directory not found: {out_dir}")
        return ProvenanceResult(
            str(out_dir),
            "FAIL",
            tuple(failures),
            system_view=system_view,
            waivers=waivers,
            waiver_reason=waiver_reason,
            strict=strict,
        )

    run = _load_json(out_dir / "run.json", failures)
    board = _load_json(out_dir / "board.json", failures)

    receipts = run.get("artifacts") if run else None
    for name in ARTIFACTS:
        artifact = out_dir / name
        if not artifact.is_file():
            failures.append(f"missing artifact: {name}")
        elif artifact.stat().st_size == 0:
            failures.append(f"empty artifact: {name}")
        elif run is not None:
            receipt = receipts.get(name) if isinstance(receipts, dict) else None
            if not isinstance(receipt, dict):
                failures.append(f"run.json missing artifact receipt for {name}")
                continue
            with artifact.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if receipt.get("sha256") != digest or receipt.get("bytes") != artifact.stat().st_size:
                failures.append(f"{name} does not match run.json sha256 or byte count")
            info = run.get("infographic")
            if (
                name == "infographic.png"
                and isinstance(info, dict)
                and info.get("published_sha256") != digest
            ):
                failures.append("infographic.png does not match run.json published_sha256")

    if board is not None:
        scenes = board.get("scenes")
        if not isinstance(scenes, list):
            failures.append("board.json scenes must be a list")
        else:
            diff_scenes = sum(1 for s in scenes if isinstance(s, dict) and s.get("type") == "diff")
            if system_view and diff_scenes:
                failures.append(
                    f"board.json contains {diff_scenes} 'diff' scene(s); System View "
                    "explainers contain zero 'diff' scenes (pass --allow-code-scenes "
                    "only for a non-System-View board)"
                )

    if run is not None:
        raw_check = run.get("check_passed")
        check_passed = raw_check if isinstance(raw_check, bool) else None
        if raw_check is not True:
            failures.append(
                f"run.json check_passed must be true (got {raw_check!r}); "
                "re-render with `xplico explain`"
            )

        verdict = _infographic_verdict(run)
        if verdict is not None and verdict != "pass":
            failures.append(f"infographic verdict must be 'pass' when recorded (got {verdict!r})")

        raw_look = run.get("look")
        look = raw_look if isinstance(raw_look, str) else None
        page_look = _page_look(out_dir / "page.html")
        if look is not None and look != expected_look:
            failures.append(
                f"look must be {expected_look!r} (run.json look={look!r}); "
                f"re-render with `xplico explain --look {expected_look}`"
            )
        if page_look is not None and page_look != expected_look:
            failures.append(
                f"look must be {expected_look!r} (page.html look={page_look!r}); "
                f"re-render with `xplico explain --look {expected_look}`"
            )
        if look is None and page_look is None:
            failures.append(
                f"look provenance missing: run.json look and page.html "
                f"--xplico-look/data-look must record {expected_look!r}"
            )
        elif look is None:
            look = page_look

        raw_voice = run.get("voice")
        voice = raw_voice if isinstance(raw_voice, str) else None
        if voice != expected_voice:
            failures.append(
                f"voice must be {expected_voice!r} (got {voice!r}); "
                f"re-render with `xplico explain --voice {expected_voice}`"
            )

        video = out_dir / "video.mp4"
        if video.is_file():
            probed = duration_probe(video)
            if probed is not None:
                duration, duration_source = float(probed), "ffprobe"
            elif shutil.which("ffprobe") is None:
                duration = _run_duration(run)
                if duration is not None:
                    duration_source = "run.json"
            if board is not None and (probed is not None or "duration" in board):
                from xplico.explainer.media import verify_media

                try:
                    verify_media(video, out_dir / "narration.wav", float(board.get("duration", 0)))
                except (TypeError, ValueError) as error:
                    failures.append(str(error))
        if duration is None:
            failures.append(
                "video duration unknown: ffprobe could not probe video.mp4. "
                "A recorded duration is usable only when ffprobe is unavailable."
            )
        elif not min_seconds <= duration <= max_seconds:
            failures.append(
                f"video duration {duration:.1f}s outside "
                f"{min_seconds:.1f}-{max_seconds:.1f}s budget"
            )

    return ProvenanceResult(
        str(out_dir),
        "PASS" if not failures else "FAIL",
        tuple(failures),
        look=look,
        voice=voice,
        duration=duration,
        duration_source=duration_source,
        check_passed=check_passed,
        infographic_verdict=verdict,
        diff_scenes=diff_scenes,
        system_view=system_view,
        waivers=waivers,
        waiver_reason=waiver_reason,
        strict=strict,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify that an explainer output directory came from `xplico explain` "
            f"with look {DEFAULT_LOOK!r}, voice {DEFAULT_VOICE!r}, and a "
            f"{DEFAULT_MIN_SECONDS:.1f}-{DEFAULT_MAX_SECONDS:.1f}s System View video."
        )
    )
    parser.add_argument("out_pos", nargs="?", type=Path, help="Explainer output directory.")
    parser.add_argument("--out", dest="out_option", type=Path, help="Explainer output directory.")
    parser.add_argument(
        "--allow-look",
        help=f"Accept this look instead of {DEFAULT_LOOK!r} (explicit opt-out).",
    )
    parser.add_argument(
        "--allow-voice",
        help=f"Accept this voice instead of {DEFAULT_VOICE!r} (explicit opt-out).",
    )
    parser.add_argument(
        "--min-seconds",
        type=float,
        default=DEFAULT_MIN_SECONDS,
        help=f"Minimum video duration in seconds (default: {DEFAULT_MIN_SECONDS}).",
    )
    parser.add_argument(
        "--max-seconds",
        type=float,
        default=DEFAULT_MAX_SECONDS,
        help=f"Maximum video duration in seconds (default: {DEFAULT_MAX_SECONDS}).",
    )
    parser.add_argument(
        "--system-view",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Require zero 'diff' scenes in board.json (default: on; --no-system-view opts out).",
    )
    parser.add_argument(
        "--allow-code-scenes",
        action="store_true",
        help="Opt out of System View: allow 'diff' scenes in board.json.",
    )
    parser.add_argument(
        "--waiver-reason",
        help=(
            "Why an opt-out waiver is accepted. Required whenever any waiver "
            "flag is passed; the reason is recorded in the JSON output."
        ),
    )
    parser.add_argument(
        "--strict",
        "--no-waivers",
        dest="strict",
        action="store_true",
        help=(
            "Fail whenever any waiver is active, even with --waiver-reason. "
            "Standard handoffs use --strict so a waived run never looks "
            "identical to a clean PASS."
        ),
    )
    args = parser.parse_args(argv)

    if args.out_pos is not None and args.out_option is not None and args.out_pos != args.out_option:
        parser.error("pass the output directory positionally or with --out, not both")
    out = args.out_option or args.out_pos
    if out is None:
        parser.error("explainer output directory is required (positional or --out)")
    if args.min_seconds > args.max_seconds:
        parser.error("--min-seconds must not exceed --max-seconds")

    waivers: list[str] = []
    if args.allow_code_scenes:
        waivers.append("--allow-code-scenes")
    if not args.system_view:
        waivers.append("--no-system-view")
    if args.allow_look is not None:
        waivers.append("--allow-look")
    if args.allow_voice is not None:
        waivers.append("--allow-voice")
    if args.max_seconds != DEFAULT_MAX_SECONDS:
        waivers.append("--max-seconds")
    result = verify_provenance(
        out,
        allow_look=args.allow_look,
        allow_voice=args.allow_voice,
        min_seconds=args.min_seconds,
        max_seconds=args.max_seconds,
        system_view=args.system_view and not args.allow_code_scenes,
        waivers=tuple(waivers),
        waiver_reason=args.waiver_reason,
        strict=args.strict,
    )
    print(json.dumps(result.as_dict()))
    return 0 if result.status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
