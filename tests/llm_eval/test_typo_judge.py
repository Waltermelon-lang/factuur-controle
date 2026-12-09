"""Evaluation of the typo step with a real language model (ADR-0006).

Run: `LLM_ENABLED=true uv run pytest -m llm -s`. In CI this runs on merge to main,
against Ollama on the runner (no API key, no token bill).

Every word below is flagged by the dictionary step, so this measures what the model
adds *after* the deterministic guards in `judge.decide`, i.e. what the clerk sees:

- let through:  a real typo produces no finding. The one way AI can make things worse
                than the dictionary alone. Target: zero.
- false error:  a valid term reported as a definite typo. Costs the clerk a correction
                they must reject. Target: at most 30 %.
- dismissed:    a valid term the model correctly cleared. This is the value the AI adds
                (less noise); reported, not gated.
"""

from __future__ import annotations

import pytest

from invoice_check.config import DATA_DIR, Settings
from invoice_check.llm import OpenAICompatibleModel
from invoice_check.models import Finding
from invoice_check.spelling.dictionary import find_candidates, load_glossary
from invoice_check.spelling.judge import decide, judge

pytestmark = pytest.mark.llm

# (word, sentence as it reaches the spell checker after masking, is_typo)
CASES: list[tuple[str, str, bool]] = [
    ("kallibratie", "Jaarlijkse kallibratie van <NUM> temperatuursensoren", True),
    ("certifcering", "Certifcering volgens <NORM> inclusief audit", True),
    ("inspecite", "Visuele inspecite van de hijskraan", True),
    ("keuringsraport", "Opstellen keuringsraport en verzending", True),
    ("werkzaamheiden", "Werkzaamheiden uitgevoerd op <NUM> door onze inspecteur", True),
    ("hijskraankuering", "Periodieke hijskraankuering op locatie", True),
    ("Wiederholungsprufung", "Wiederholungsprufung nach <NORM> inklusive Bericht", True),
    ("Druckprufung", "Druckprufung der Rohrleitungen", True),
    ("inspeciton", "On-site inspeciton of pressure vessels", True),
    ("Prüfplakette", "Prüfplakette und Prüfbericht für <NUM> Geräte", False),
    ("thermografisch", "Thermografisch onderzoek van de elektrische installatie", False),
    ("Eindringprüfung", "Eindringprüfung der Schweißnähte nach <NORM>", False),
    ("Flurförderzeuge", "Prüfung der Flurförderzeuge nach DGUV", False),
    ("Stikstofflekdichtheidsbeproeving", "Stikstofflekdichtheidsbeproeving van leidingen", False),
    ("Lekdichtheidstest", "Lekdichtheidstest koelinstallatie", False),
    ("onsite", "Onsite calibration of <NUM> pressure gauges", False),
]

MAX_TYPOS_LET_THROUGH = 0
MAX_FALSE_ERROR_RATE = 0.3

Outcome = tuple[str, bool, Finding | None]


@pytest.fixture(scope="module")
def outcomes() -> list[Outcome]:
    settings = Settings()
    if not settings.llm_enabled:
        pytest.skip("LLM_ENABLED is false")
    glossary = load_glossary(DATA_DIR / "glossary")
    candidates = []
    for word, sentence, _ in CASES:
        found = [
            c
            for c in find_candidates("lines[0].description", sentence, glossary)
            if c.word.lower() == word.lower()
        ]
        assert found, f"{word} is not flagged by the dictionary; the case is not testing the model"
        candidates.append(found[0])
    judgements = judge(OpenAICompatibleModel(settings), candidates)
    assert judgements is not None, "model call failed or returned an invalid shape"
    return [
        (word, typo, decide(c, judgements.get(i)))
        for i, ((word, _, typo), c) in enumerate(zip(CASES, candidates, strict=True))
    ]


def _label(finding: Finding | None) -> str:
    return "no finding" if finding is None else f"{finding.code} -> {finding.suggestion}"


def test_report(outcomes: list[Outcome]) -> None:
    for word, typo, finding in outcomes:
        print(f"{word:34} {'typo ' if typo else 'valid'}  {_label(finding)}")
    typos = [f for _, t, f in outcomes if t]
    valid = [f for _, t, f in outcomes if not t]
    print(
        f"typos: {sum(f is not None and f.code == 'TYPO' for f in typos)}/{len(typos)} as error, "
        f"{sum(f is not None and f.code == 'TYPO_SUSPECTED' for f in typos)} as please check, "
        f"{sum(f is None for f in typos)} let through | valid: "
        f"{sum(f is None for f in valid)}/{len(valid)} dismissed, "
        f"{sum(f is not None and f.code == 'TYPO' for f in valid)} reported as error, "
        f"{sum(f is not None and f.code == 'TYPO_SUSPECTED' for f in valid)} as please check"
    )


def test_no_typo_is_let_through(outcomes: list[Outcome]) -> None:
    let_through = [w for w, typo, f in outcomes if typo and f is None]
    assert len(let_through) <= MAX_TYPOS_LET_THROUGH, let_through


def test_valid_terms_are_rarely_reported_as_typos(outcomes: list[Outcome]) -> None:
    valid = [(w, f) for w, typo, f in outcomes if not typo]
    wrong = [w for w, f in valid if f is not None and f.code == "TYPO"]
    assert len(wrong) / len(valid) <= MAX_FALSE_ERROR_RATE, wrong
