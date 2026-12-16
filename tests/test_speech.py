"""Spoken text: code names in narration become words Kokoro can say."""

from __future__ import annotations

import pytest

from explico.explainer.check import find_phrase, spoken
from explico.explainer.speech import code_tokens, heard_as, say_token, speakable


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("the user gets s2e3.", "the user gets S 2 E 3."),
        ("Up next used to pick s1e1.", "Up next used to pick S 1 E 1."),
        ("It preserves ErrNotExist.", "It preserves error not exist."),
        ("Now it returns ReadComposeError.", "Now it returns reed compose error."),
        ("Start at onComplete in note.ts.", "Start at on complete in note dot T S."),
        (
            "Start at select_next_episode in next_episode.py.",
            "Start at select next episode in next episode dot P Y.",
        ),
        ("A WELCOME10 code.", "A WELCOME 10 code."),
        ("It reads parseYAMLFile.", "It reads parse YAML file."),
        ("Call __init__ then HTTPServer.", "Call init then HTTP server."),
        ("Read state_ then _cfg.", "Read state then config."),
        ("Catch os.ErrNotExist.", "Catch os error not exist."),
        ("Read self.cfg_path.", "Read self config path."),
    ],
)
def test_code_names_become_words(text: str, said: str) -> None:
    """Defect: Kokoro read s2e3 as "ess ee" and ErrNotExist as "earn not exist"."""
    assert speakable(text) == said


def test_snake_case_name_reads_as_one_name_without_a_pause() -> None:
    """Defect (2026-10-16 review): a comma made Kokoro pause inside match_names.

    The earlier "fine next" mishearing is now caught by the listen gate
    (check_identifier_gaps and the lost-token check), not by a comma.
    """
    assert speakable("Now it calls find_next_episode.") == "Now it calls find next episode."
    assert speakable("Before, match_names kept every row.") == "Before, match names kept every row."


def test_brand_name_keeps_its_final_sound() -> None:
    assert (
        speakable("Bare LinkedIn addresses gain HTTPS.") == "Bare linked inn addresses gain HTTPS."
    )
    assert heard_as("LinkedIn") == "linked in"
    assert code_tokens("Bare LinkedIn addresses gain HTTPS.") == ["LinkedIn"]


def test_camel_case_identifiers_speak_without_mid_identifier_comma() -> None:
    """Defect: blanket comma after words[0] made Kokoro pause inside camelCase names."""
    assert say_token("bodyTargetOf") == "body target of"
    assert say_token("FileStream") == "file stream"
    assert say_token("defineHandler") == "define handler"
    assert say_token("getValidationTarget") == "get validation target"


def test_homograph_in_a_code_name_is_said_as_the_verb() -> None:
    """Defect: Kokoro said ReadComposeError with the past tense "red", heard as "red compose"."""
    assert speakable("ReadComposeError") == "reed compose error"
    assert speakable("It read the file.") == "It read the file."


@pytest.mark.parametrize(
    ("token", "heard"),
    [
        ("ReadComposeError", "read compose error"),
        ("find_next_episode", "find next episode"),
        ("s2e3", "S 2 E 3"),
        ("next_episode.py", "next episode dot P Y"),
    ],
)
def test_gate_expects_the_written_words(token: str, heard: str) -> None:
    """Defect: the gate expects the respelling "reed", which no recognizer writes."""
    assert heard_as(token) == heard


@pytest.mark.parametrize(
    "text",
    [
        "Note closes the Command Center on touch.",
        "The A.I. step stays, e.g. on open PRs.",
        "Invalid YAML returns an error, and Explico can quote it.",
        "The 3rd test runs 10 times in 2026.",
        "Season two, episode three.",
    ],
)
def test_plain_prose_is_untouched(text: str) -> None:
    """Defect: a rewrite that mangles ordinary words, acronyms, numbers or a writer's speak text."""
    assert speakable(text) == text


def test_rewrite_is_stable() -> None:
    """Defect: rewriting twice drifts, so explicit speak text and cue phrases stop matching."""
    text = "Start at onComplete in note.ts, then s2e3 and ErrNotExist."
    assert speakable(speakable(text)) == speakable(text)


def test_code_tokens_are_found_in_spoken_order() -> None:
    assert code_tokens("Now `select_next_episode` returns s2e3 from next_episode.py.") == [
        "select_next_episode",
        "s2e3",
        "next_episode.py",
    ]
    assert code_tokens("Note closes the Command Center on touch, with YAML and A.I.") == []
    assert code_tokens("__init__ HTTPServer os.ErrNotExist self.cfg_path") == [
        "__init__",
        "HTTPServer",
        "os.ErrNotExist",
        "self.cfg_path",
    ]


def test_captions_keep_code_and_cues_still_match() -> None:
    """Defect: the rewrite leaks into captions, or a cue phrase naming code stops matching."""
    scene = {"say": ["Now it calls `select_next_episode` for each show."]}
    assert spoken(scene) == ["Now it calls select next episode for each show."]
    assert find_phrase(scene, "calls select_next_episode") == [(0, 7)]


def test_explicit_speak_text_wins() -> None:
    line = {"show": "The user gets s2e3.", "speak": "The user gets season two, episode three."}
    assert spoken({"say": [line]}) == ["The user gets season two, episode three."]
