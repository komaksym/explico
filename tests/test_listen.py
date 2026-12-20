"""Listening gate: a speech recognizer must hear every code name the narration says."""

from __future__ import annotations

import json
import shutil
import sys
from bisect import bisect_left
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from explico.explainer import listen
from explico.explainer.listen import ListenError, check_tokens, find_engine
from explico.explainer.speech import code_tokens
from explico.explainer.voice import Backend, VoiceError, available

SHOP_BOARD = Path(__file__).resolve().parent / "data" / "boards" / "shop.json"


@pytest.mark.parametrize(
    ("narration", "spoken", "paused_index", "at"),
    [
        ("Use ErrNotExist twice: ErrNotExist.", "error not exist error not exist", 4, 3),
        ("Use WELCOME10.", "welcome ten", 1, 0),
        ("Use next_episode.py.", "next episode dot p y", 3, 0),
    ],
)
def test_identifier_gaps_check_spoken_occurrences(
    narration: str, spoken: str, paused_index: int, at: int
) -> None:
    board = {"scenes": [{"say": [narration]}]}
    words = []
    for i, word in enumerate(spoken.split()):
        start = i * 0.1 + (0.3 if i >= paused_index else 0.0)
        words.append({"word": word, "start": start, "end": start + 0.08})
    assert all(check.ok for check in check_tokens(board, spoken))
    expected = code_tokens(narration)[-1]
    assert listen.check_identifier_gaps(board, words) == [
        {"token": expected, "gap": 0.32, "at": at}
    ]


def test_offline_whisper_needs_a_local_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def load_model(name: str) -> SimpleNamespace:
        calls.append(name)
        return SimpleNamespace(transcribe=lambda *_args, **_kwargs: {"text": "ok"})

    monkeypatch.setenv("EXPLICO_WHISPER_OFFLINE", "1")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setitem(
        sys.modules,
        "whisper",
        SimpleNamespace(__version__="test", load_model=load_model),
    )
    with pytest.raises(ListenError, match="Whisper base checkpoint"):
        find_engine("whisper")
    assert not calls

    checkpoint = tmp_path / "whisper" / "base.pt"
    checkpoint.parent.mkdir()
    checkpoint.touch()
    assert find_engine("whisper").transcribe(tmp_path / "audio.wav") == "ok"
    assert calls == [str(checkpoint)]


LIBRARYSYNC_SAY = [
    "Now up next starts after the furthest watched episode.",
    "Earlier unwatched episodes are skipped, and the user gets s2e3.",
    "Now it calls `select_next_episode` for each show.",
    "Start review at `select_next_episode` in next_episode.py.",
]
# Parakeet's transcript of the 2026-10-09 librarysync-98 narration, cut to these sentences.
LIBRARYSYNC_HEARD = (
    "Now Up Next starts after the furthest watched episode. Earlier unwatched episodes are "
    "skipped, and the user gets SC. Now it calls select next episode for each show. "
    "Start review at select next episode in next episode. Pie."
)


def _board(*say: str) -> dict[str, Any]:
    return {"scenes": [{"say": list(say)}]}


def test_recorded_defects_are_lost() -> None:
    """Regression: the shipped narration lost s2e3 and .py, and the gate has to say so."""
    checks = check_tokens(_board(*LIBRARYSYNC_SAY), LIBRARYSYNC_HEARD)
    assert {c.token for c in checks if not c.ok} == {"s2e3", "next_episode.py"}
    assert {c.token for c in checks if c.ok} == {"select_next_episode"}


def test_error_name_heard_as_other_words_is_lost() -> None:
    board = _board("The read-error test preserves ErrNotExist in the error chain.")
    garbled = "The readerror test preserves or not exist in the error chain."
    clear = "The red error test preserves error not exist in the error chain."
    assert not check_tokens(board, garbled)[0].ok
    assert check_tokens(board, clear)[0].ok


def test_inflected_error_name_still_fails_strict_matching() -> None:
    board = _board("The constant is ErrNotExist.")
    assert not check_tokens(board, "The constant is error not exists.")[0].ok


def test_spelled_numbers_and_spacing_count_as_heard() -> None:
    board = _board("The user gets s2e3.", "A WELCOME10 code, in note.ts.")
    heard = "The user gets S two E three. A welcome ten code, in Note, TS."
    assert all(c.ok for c in check_tokens(board, heard))


def test_every_occurrence_must_be_heard() -> None:
    """Defect: one clear mention hides a garbled second one."""
    board = _board("It calls `apply_discount`.", "Then `apply_discount` runs again.")
    (check,) = check_tokens(board, "It calls apply discount. Then apply this count runs again.")
    assert (check.said, check.heard, check.ok) == (2, 1, False)


def test_no_engine_fails_with_install_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXPLICO_MUESLI_CLI", "/nonexistent/muesli-cli")
    monkeypatch.setattr(listen, "MUESLI_APP_CLI", Path("/nonexistent/app-cli"))
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setitem(sys.modules, "whisper", None)
    with pytest.raises(ListenError, match="Muesli") as error:
        find_engine("auto")
    assert "openai-whisper" in str(error.value)


@pytest.mark.parametrize(
    "heard", ["apply discount code", "apply_discount_code", "ApplyDiscountCode"]
)
def test_longer_name_cannot_satisfy_shorter_name(heard: str) -> None:
    checks = check_tokens(_board("Call apply_discount and apply_discount_code."), heard)
    assert [(c.token, c.heard) for c in checks] == [
        ("apply_discount", 0),
        ("apply_discount_code", 1),
    ]


def test_equal_pronunciations_need_distinct_occurrences() -> None:
    board = _board("Call apply_discount and ApplyDiscount.")
    assert sum(c.heard for c in check_tokens(board, "Call apply discount.")) == 1
    assert all(c.ok for c in check_tokens(board, "Apply discount. Apply discount."))


@pytest.mark.parametrize(
    "transcript",
    [
        "foo bar baz qux then foobarbazqux",
        "foo bar bazqux then foo barbaz qux",
        "foo barbaz qux then foo bar bazqux",
    ],
)
def test_longer_name_uses_occurrence_without_shorter_overlap(transcript: str) -> None:
    checks = check_tokens(_board("Call fooBar and fooBarBazQux."), transcript)
    assert [(check.token, check.heard) for check in checks] == [
        ("fooBar", 1),
        ("fooBarBazQux", 1),
    ]


def test_compact_longer_name_leaves_split_shorter_name_available() -> None:
    checks = check_tokens(_board("Call fooBar and fooBarBaz."), "foo bar baz then foobarbaz")
    assert all(check.ok for check in checks)


def test_overlapping_names_use_distinct_occurrences_when_available() -> None:
    board = _board("Say `alpha_bravo` and `alpha_alpha`.")
    checks = check_tokens(board, "alpha alpha bravo alpha alpha alpha")
    assert [(check.token, check.heard) for check in checks] == [
        ("alpha_bravo", 1),
        ("alpha_alpha", 1),
    ]


def test_independent_span_groups_do_not_multiply_search(monkeypatch: pytest.MonkeyPatch) -> None:
    stems = [
        "account",
        "asset",
        "bucket",
        "cache",
        "client",
        "comment",
        "device",
        "event",
        "folder",
        "graph",
        "invoice",
        "message",
    ]
    names = [name for stem in [*stems, "missing"] for name in (f"load_{stem}", f"{stem}_state")]
    board = _board("Inspect " + ", ".join(f"`{name}`" for name in names) + ".")
    segments = [f"load {stem} state" for stem in stems]
    transcript = " then ".join([*segments, "load missing state", *segments])
    lookups = 0

    def counted_bisect(*args: Any, **kwargs: Any) -> int:
        nonlocal lookups
        lookups += 1
        assert lookups < 5_000
        return bisect_left(*args, **kwargs)

    monkeypatch.setattr(listen, "bisect_left", counted_bisect)
    assert [check.token for check in check_tokens(board, transcript) if not check.ok] == [
        "load_missing"
    ]
    assert all(check.ok for check in check_tokens(board, transcript + " then load missing state"))


def test_inconclusive_span_search_is_recorded_in_cli_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from explico.cli import main

    board = _board("Say `alpha_bravo` and `alpha_alpha`.")
    (tmp_path / "board.json").write_text(json.dumps(board))
    (tmp_path / "run.json").write_text('{"voice":"fixture"}')
    (tmp_path / "narration.wav").touch()
    engine = listen.Engine(
        "fixture", "fixture", "fixture", lambda _: "alpha alpha bravo alpha alpha alpha"
    )
    monkeypatch.setattr(listen, "find_engine", lambda _: engine)
    monkeypatch.setattr(listen, "select", lambda _: object())
    monkeypatch.setattr(listen, "calibrate", lambda *_: {"passed": True})
    monkeypatch.setattr(listen, "SPAN_SEARCH_BUDGET", 0, raising=False)

    assert main(["listen", str(tmp_path)]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out)["inconclusive"] == ["alpha_bravo"]
    assert "alpha_bravo" in output.err
    report = json.loads((tmp_path / "listening.json").read_text())
    assert report["inconclusive"] == ["alpha_bravo"]
    assert report["lost"] == []
    assert report["passed"] is False


def test_missing_recorded_backend_is_a_cli_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from explico.cli import main

    def missing(name: str) -> Backend:
        raise VoiceError(f"{name} is unavailable")

    (tmp_path / "run.json").write_text('{"voice":"kokoro"}')
    (tmp_path / "narration.wav").touch()
    monkeypatch.setattr(listen, "select", missing)
    monkeypatch.setattr(listen, "find_engine", lambda choice: object())
    assert main(["listen", str(tmp_path)]) != 0
    assert "kokoro is unavailable" in capsys.readouterr().err


@pytest.mark.needs_recognizer
def test_explain_then_listen_hears_every_code_name(tmp_path: Path) -> None:
    """E2E: a Kokoro video naming code passes the gate, which checks itself on planted controls.

    macOS say reads "S 2 E 3" as "season 2, episode 3", so only Kokoro can stand in here.
    """
    if not available("kokoro"):
        pytest.skip("needs the voice extra: uv sync --extra voice")
    try:
        find_engine("auto")
    except ListenError as error:
        pytest.skip(str(error))
    from explico.cli import main

    board = json.loads(SHOP_BOARD.read_text())
    board["scenes"][-1]["say"].append(
        "Start review at `apply_discount` in cart.py, with the WELCOME10 code."
    )
    board_path = tmp_path / "board.json"
    board_path.write_text(json.dumps(board))
    from test_e2e_infographic import brief_without_infographic, render_brief_png

    seed = brief_without_infographic(tmp_path, board_path)
    drawn = render_brief_png(
        json.loads((seed / "infographic" / "brief.json").read_text()), tmp_path / "drawn.png"
    )
    out = tmp_path / "out"
    explain = ["explain", "--source", "fixture:shop", "--store", str(tmp_path / "store")]
    explain += ["--board", str(board_path), "--voice", "kokoro", "--out", str(out)]
    explain += ["--infographic", str(drawn)]
    assert main(explain) == 0
    (folder,) = [p for p in out.iterdir() if (p / "narration.wav").is_file()]

    assert main(["listen", str(folder)]) == 0

    report = json.loads((folder / "listening.json").read_text())
    assert report["passed"] is True
    assert report["engine"]["name"] in ("parakeet", "whisper") and report["engine"]["model"]
    assert report["calibration"]["passed"] is True
    assert (folder / "listening" / "control-good.wav").is_file()
    heard = {t["token"]: t for t in report["tokens"]}
    assert {"apply_discount", "cart.py", "WELCOME10"} <= set(heard)
    assert all(t["ok"] for t in heard.values())
