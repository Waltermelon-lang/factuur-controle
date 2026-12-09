"""The typo check as one step: mask, find unknown words, optionally ask a model (ADR-0003).

Returns the findings, what happened with the model, and the exact payload sent to it,
so the API can show the clerk precisely what left the system (ADR-0004).
"""

from __future__ import annotations

from collections.abc import Iterable

from invoice_check.llm import LanguageModel
from invoice_check.models import Finding, Invoice, LlmInfo, Severity
from invoice_check.spelling.dictionary import Candidate, checkable_words, find_candidates
from invoice_check.spelling.judge import build_messages, decide, judge, suspected
from invoice_check.spelling.masking import mask


def _collect(
    invoice: Invoice, names: list[str], glossary: frozenset[str], cap: int, max_words: int
) -> tuple[list[Candidate], list[Finding]]:
    """Unknown words across the text fields, with two bounds on the work per invoice.

    At most `max_words` distinct words are looked up, and at most `cap` unknown words are
    reported. Beyond either bound a review finding says the text was not fully checked,
    so a long or odd text never passes silently.
    """
    masked = [(field, mask(text, names)) for field, text in invoice.text_fields()]
    known: dict[str, bool] = {}
    candidates: list[Candidate] = []
    for field, text in masked:
        room = cap - len(candidates)
        candidates += find_candidates(
            field, text, glossary, limit=room + 1, known=known, max_words=max_words
        )
        if len(candidates) > cap:
            overflow = Finding(
                code="TOO_MANY_UNKNOWN_WORDS",
                severity=Severity.REVIEW,
                field=field,
                params={"limit": cap},
            )
            return candidates[:cap], [overflow]
    distinct = set().union(*(checkable_words(text) for _, text in masked))
    if len(distinct) > max_words:
        too_long = Finding(
            code="TEXT_TOO_LONG_TO_CHECK",
            severity=Severity.REVIEW,
            field=masked[-1][0],
            params={"limit": max_words, "words": len(distinct)},
        )
        return candidates, [too_long]
    return candidates, []


def check_spelling(
    invoice: Invoice,
    glossary: frozenset[str],
    names: Iterable[str],
    model: LanguageModel | None,
    cap: int,
    max_words: int,
) -> tuple[list[Finding], LlmInfo, list[dict[str, str]] | None]:
    candidates, overflow = _collect(invoice, list(names), glossary, cap, max_words)

    if not candidates:
        return overflow, LlmInfo(status="not_needed" if model else "disabled"), None
    if model is None:
        return [*map(suspected, candidates), *overflow], LlmInfo(status="disabled"), None

    payload = build_messages(candidates)
    judgements = judge(model, candidates)
    if judgements is None:
        info = LlmInfo(status="unavailable", provider=model.provider, model=model.model)
        return [*map(suspected, candidates), *overflow], info, payload

    info = LlmInfo(status="used", provider=model.provider, model=model.model)
    decided = (decide(c, judgements.get(i)) for i, c in enumerate(candidates))
    return [*(f for f in decided if f is not None), *overflow], info, payload
