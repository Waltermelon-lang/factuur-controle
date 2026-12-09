"""Unit tests for the spelling helpers: distances, masking, thresholds, suggestions."""

from __future__ import annotations

import pytest

from invoice_check.config import Settings
from invoice_check.engine import run_checks
from invoice_check.spelling.dictionary import (
    dominant_languages,
    edit_distance,
    find_candidates,
    load_glossary,
    suggest,
)
from invoice_check.spelling.masking import mask
from tests.conftest import make_invoice


@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [
        ("kitten", "sitting", 3),
        ("", "abc", 3),
        ("abc", "", 3),
        ("kalibratie", "kalibratie", 0),
        ("Kalibratie", "kalibratie", 0),  # case-insensitive
        ("kallibratie", "kalibratie", 1),
        ("ab", "ba", 2),  # plain Levenshtein: a swap is two edits
    ],
)
def test_edit_distance(a: str, b: str, distance: int) -> None:
    assert edit_distance(a, b) == distance


def test_longest_name_is_masked_first_and_case_is_ignored() -> None:
    names = ["Waterveld", "Gemeente Waterveld"]
    assert mask("Factuur voor gemeente waterveld", names) == "Factuur voor <NAME>"


@pytest.fixture(scope="module")
def glossary(settings_module: Settings) -> frozenset[str]:
    return load_glossary(settings_module.data_dir / "glossary")


@pytest.fixture(scope="module")
def settings_module() -> Settings:
    return Settings(llm_enabled=False)


def test_candidates_skip_short_words_and_acronyms_but_keep_going(glossary: frozenset[str]) -> None:
    text = "ab xqz XQZT een korte kallibratie Kallibratie test van de week"
    found = find_candidates("note", text, glossary)
    assert [c.word for c in found] == ["xqz", "kallibratie"]  # repeat in other case: once
    assert found[1].context == "XQZT een korte kallibratie Kallibratie test van"  # 3 + 3 words


@pytest.mark.parametrize(
    ("word", "order", "expected"),
    [
        ("teh", ["en", "nl", "de"], ("the", 1)),  # most frequent of the one-edit options
        ("Teh", ["en", "nl", "de"], ("The", 1)),  # capitalisation kept
        ("kerung", ["nl", "en", "de"], ("kering", 1)),
        ("xyzzy", ["en", "nl", "de"], ("dizzy", 2)),  # short word: two edits allowed
        ("abcdefg", ["nl", "en", "de"], (None, None)),  # 7 letters: no two-edit search
    ],
)
def test_suggest(word: str, order: list[str], expected: tuple[str | None, int | None]) -> None:
    assert suggest(word, order) == expected


def test_language_order_follows_the_text() -> None:
    assert dominant_languages(["Prüfung", "der", "Druckbehälter", "nach", "Norm"])[0] == "de"
    assert dominant_languages(["Inspection", "of", "the", "pressure", "vessels"])[0] == "en"
    assert dominant_languages(["Keuring", "van", "de", "drukvaten"])[0] == "nl"


@pytest.mark.parametrize(("unknown_words", "overflow"), [(3, False), (4, True)])
def test_cap_is_exact(unknown_words: int, overflow: bool) -> None:
    capped = Settings(llm_enabled=False, max_typo_candidates=3)
    note = " ".join(["qwrtzpklm", "bxcvnmlkj", "zzxqwvbnm", "pqwmzxkrt"][:unknown_words])
    codes = [f.code for f in run_checks(make_invoice(note=note), capped, None).findings]
    assert codes.count("TYPO_SUSPECTED") == 3
    assert ("TOO_MANY_UNKNOWN_WORDS" in codes) is overflow
