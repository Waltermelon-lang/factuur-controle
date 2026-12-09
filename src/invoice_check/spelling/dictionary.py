"""Find typo candidates with NL/EN/DE dictionaries, a domain glossary and compound splitting.

This step is deterministic. It only *flags* words; whether a flagged word is really a
typo is decided by the language model when enabled, or by a person otherwise
(ADR-0003).

Dutch and German glue words together ("keuringsrapport", "Druckbehälterprüfung"),
and no dictionary lists every compound. We therefore accept a word that splits into
known parts, but *not* when a known word is one keystroke away. Without that guard
"werkzaamheiden" would pass as "werkzaam" + "heiden" instead of being flagged as a
typo of "werkzaamheden".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path

from spellchecker import SpellChecker

LANGUAGES = ("nl", "de", "en")
COMPOUND_LANGUAGES = ("nl", "de")
LINKING = ("", "s", "es", "en", "n", "e")  # Dutch/German linking elements ("tussen-s", "Fugen-s")
MIN_PART = 4
MIN_COMPOUND = 8
MAX_TWO_EDIT_LENGTH = 6
MAX_ACRONYM_LENGTH = 5
MAX_PARTS = 4

_WORD = re.compile(r"<[A-Z]+>|[^\W\d_]+(?:['’][^\W\d_]+)?")


@dataclass(frozen=True)
class Candidate:
    word: str
    field: str
    context: str
    language: str
    suggestion: str | None
    suggestion_distance: int | None = None  # edits between word and dictionary suggestion


@cache
def _checker(language: str) -> SpellChecker:
    return SpellChecker(language=language)


def warm_up() -> None:
    """Load the three dictionaries now (seconds), not during the first request."""
    for language in LANGUAGES:
        _checker(language)


@cache
def load_glossary(path: Path) -> frozenset[str]:
    words: set[str] = set()
    for file in sorted(path.glob("*.txt")):
        for line in file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                words.add(line.lower())
    return frozenset(words)


def _in_dictionary(word: str, language: str) -> bool:
    return word in _checker(language).word_frequency


def _has_close_neighbour(word: str) -> bool:
    """True if a dictionary word is one edit away (then a 'compound' is more likely a typo)."""
    for language in LANGUAGES:
        checker = _checker(language)
        if checker.known(checker.edit_distance_1(word)):
            return True
    return False


# Bounded: every unique word adds entries, so an unbounded cache grows for as long as the
# server runs (measured: +71 MB per 20,000 unique words).
@lru_cache(maxsize=20_000)
def _splits(word: str, language: str, parts_left: int = MAX_PARTS) -> bool:
    if parts_left == 0:
        return False
    for end in range(MIN_PART, len(word) + 1):
        head = word[:end]
        if not _in_dictionary(head, language):
            continue
        rest = word[end:]
        if not rest:
            return parts_left < MAX_PARTS  # a compound needs at least two parts
        for link in LINKING:
            if rest.startswith(link):
                tail = rest[len(link) :]
                if len(tail) >= MIN_PART and (
                    _in_dictionary(tail, language) or _splits(tail, language, parts_left - 1)
                ):
                    return True
    return False


def is_known(word: str, glossary: frozenset[str]) -> bool:
    lower = word.lower()
    if lower in glossary or any(_in_dictionary(lower, lang) for lang in LANGUAGES):
        return True
    if len(lower) >= MIN_COMPOUND and any(_splits(lower, lang) for lang in COMPOUND_LANGUAGES):
        return not _has_close_neighbour(lower)
    return False


# Narrow, high-precision near-misses for compounds. Trying *every* one-edit variant of
# a long compound is useless: with ~340k-word dictionaries almost any variant splits
# into "known" parts, valid words included. Two typo types are precise, measured on the
# labelled set in tests/llm_eval (all 3 compound typos found, 1 of 7 valid words hit):
# a missing umlaut ("Druckprufung", typed on a non-German keyboard) and two swapped
# letters ("hijskraankuering").
_UMLAUTS = (("ue", "ü"), ("oe", "ö"), ("ae", "ä"), ("u", "ü"), ("o", "ö"), ("a", "ä"))


def _compound_near_misses(lower: str) -> list[str]:
    variants: list[str] = []
    for plain, umlaut in _UMLAUTS:
        start = lower.find(plain)
        while start != -1:
            variants.append(lower[:start] + umlaut + lower[start + len(plain) :])
            start = lower.find(plain, start + 1)
    for i in range(len(lower) - 1):
        if lower[i] != lower[i + 1]:
            variants.append(lower[:i] + lower[i + 1] + lower[i] + lower[i + 2 :])
    return variants


def suggest(
    word: str, language_order: list[str], glossary: frozenset[str] = frozenset()
) -> tuple[str | None, int | None]:
    """Closest known spelling, deterministic. Returns (suggestion, edit distance).

    First the most frequent dictionary word one edit away (two for short words), in the
    dominant language of the text; then an umlaut or letter-swap variant that is a known
    word or compound.
    """
    lower = word.lower()
    for rank, language in enumerate(language_order):
        checker = _checker(language)
        distance = 1
        options = checker.known(checker.edit_distance_1(lower))
        # Two edits only for short words in the text's main language. The search costs about
        # 0.1 s per letter per language (measured), and an invoice can hold 25 unknown words;
        # long typos are almost always one edit (transpositions included) from the word.
        if not options and rank == 0 and len(lower) <= MAX_TWO_EDIT_LENGTH:
            distance = 2
            options = checker.known(checker.edit_distance_2(lower))
        if options:
            best = max(options, key=lambda w: checker.word_frequency[w])
            return _match_case(word, best), distance
    if len(lower) >= MIN_COMPOUND:
        for variant in _compound_near_misses(lower):
            if (
                variant in glossary
                or any(_in_dictionary(variant, lang) for lang in LANGUAGES)
                or any(_splits(variant, lang) for lang in COMPOUND_LANGUAGES)
            ):
                return _match_case(word, variant), 1
    return None, None


def _match_case(word: str, suggestion: str) -> str:
    """KALLIBRATIE -> KALIBRATIE, Kallibratie -> Kalibratie, kallibratie -> kalibratie."""
    if word.isupper():
        return suggestion.upper()
    return suggestion.capitalize() if word[:1].isupper() else suggestion


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance, case-insensitive."""
    a, b = a.lower(), b.lower()
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def dominant_languages(words: list[str]) -> list[str]:
    counts = {lang: sum(_in_dictionary(w.lower(), lang) for w in words) for lang in LANGUAGES}
    return sorted(LANGUAGES, key=lambda lang: counts[lang], reverse=True)


def _checkable(token: str) -> bool:
    """Placeholders, words under 3 letters and short all-caps acronyms (NDO, BTW) are
    skipped. Longer all-caps words are checked: a whole line in capitals still has typos."""
    if token.startswith("<") or len(token) < 3:
        return False
    return not (token.isupper() and len(token) <= MAX_ACRONYM_LENGTH)


def checkable_words(masked_text: str) -> set[str]:
    """The distinct words (lower case) the typo check would look up in this text."""
    return {t.lower() for t in _WORD.findall(masked_text) if _checkable(t)}


def find_candidates(
    field: str,
    masked_text: str,
    glossary: frozenset[str],
    context_words: int = 3,
    limit: int | None = None,
    known: dict[str, bool] | None = None,
    max_words: int | None = None,
) -> list[Candidate]:
    """Unknown words in one field, with a deterministic suggestion; stops after `limit`.

    `known` caches each word's lookup and can be shared across fields; once it holds
    `max_words` words, new words are no longer looked up. Each lookup can cost a few
    milliseconds (compound splitting), so this bounds the work per invoice.
    """
    known = {} if known is None else known
    tokens = _WORD.findall(masked_text)
    words = [t for t in tokens if not t.startswith("<")]
    order = dominant_languages(words)
    candidates: list[Candidate] = []
    seen: set[str] = set()
    for index, token in enumerate(tokens):
        if not _checkable(token):
            continue
        lower = token.lower()
        if lower not in known:
            if max_words is not None and len(known) >= max_words:
                continue
            known[lower] = is_known(token, glossary)
        if lower in seen or known[lower]:
            continue
        if limit is not None and len(candidates) >= limit:
            break
        seen.add(lower)
        start, end = max(0, index - context_words), index + context_words + 1
        suggestion, distance = suggest(token, order, glossary)
        candidates.append(
            Candidate(
                word=token,
                field=field,
                context=" ".join(tokens[start:end]),
                language=order[0],
                suggestion=suggestion,
                suggestion_distance=distance,
            )
        )
    return candidates
