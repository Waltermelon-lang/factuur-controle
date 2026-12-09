# ADR-0003: Spelling: dictionary and glossary flag candidates, LLM judges them

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

Invoice text mixes Dutch, English and German, plus standard codes (`NEN-EN-ISO 9001:2015`, `DIN EN 13445`), technical terms, compounds (*Druckbehälterprüfung*, *keuringsrapport*) and names.
A plain spell checker produces many false alarms here, and false alarms erode the clerk's trust in the tool.

## Decision

A three-step pipeline:

1. **Mask (rules):** before checking, replace standard codes, PO numbers, amounts, dates, e-mail addresses and known customer and product names with placeholders.
2. **Candidates (dictionary):** `pyspellchecker` with the `nl`, `en` and `de` dictionaries plus a domain glossary (`src/invoice_check/data/glossary/*.txt`). A word found in none of them becomes a *candidate*.
3. **Judgement (LLM, optional):** only the candidates go to the model, each with about five words of context.
   - The answer is constrained with a JSON schema (`id`, `is_typo`, `suggestion`, `confident`) and validated with Pydantic.
   - If the model is unsure, or the call fails, the candidate goes back to the clerk as `TYPO_SUSPECTED` (severity `review`).

**Compounds.** Dutch and German glue words together, and no dictionary lists every compound. A word of 8 or more letters is accepted if it splits into known parts (with linking elements such as *-s-* and *-en-*), **unless** a known word is one edit away. Without that guard, *werkzaamheiden* would pass as *werkzaam* + *heiden* instead of being flagged as a typo of *werkzaamheden*.

The dictionary check is tested on 17 hand-picked words (`tests/test_spelling.py`): 10 valid terms and compounds, all accepted (*Druckbehälterprüfung*, *Sachverständigenprüfung*, *hijskraankeuring*, …), and 7 typos, all flagged (*keuringsraport*, *hijskraankuering*, *Wiederholungsprufung*, …). The words were chosen to cover each rule (compounds, umlauts, swapped letters, a short word that could split into two known words). The set is not a random sample, so it shows that each rule works, not how often a real invoice would be wrongly flagged. *Prüfbericht* is not accepted by the compound splitter (the stem *prüf* is not a dictionary word), so it is in the glossary.

**Why a small model is weak at this, measured** (`uv run python -m scripts.llm_experiments <model>`, 2026-12-08, the same 16 labelled words that the dictionary flags: 9 typos, 7 valid terms):

| Setup | qwen3:4b: typos caught (of 9) | qwen3:4b: valid terms called a typo (of 7) | qwen3:8b: typos caught (of 9) | qwen3:8b: valid terms called a typo (of 7) |
|---|---|---|---|---|
| Our prompt ("compounds are NOT typos"), all words in one call | 7 | 4 | 8 | 1 |
| Our prompt, one word per call | 0 | 0 | 0 | 0 |
| Neutral "compare letter by letter" prompt, one call | 9 | 2 | 9 | 2 |
| Neutral prompt, one word per call | 8 | 2 | 9 | 2 |
| Forced choice "A: kallibratie or B: kalibratie?" | 8 | 0 | 9 | 0 |
| Neutral prompt, thinking mode on (about 40 s and 26 s) | 2 | 1 | 9 | 0 |

The same model goes from 0/9 to 9/9 depending on how the question is framed: it does not judge spelling so much as follow the prompt. LLMs see sub-word tokens, not letters, so a doubled *l* or a missing umlaut is nearly invisible, and a 4B model knows too little Dutch and German technical vocabulary to tell *hijskraankuering* (typo) from *Lekdichtheidstest* (valid). Comparing two given spellings (forced choice) is what small models do well, and the larger model is clearly better.

**Consequence: corrections come from rules, the model only weighs in.**

- The dictionary step proposes a deterministic correction for each candidate: a dictionary word one edit away, or, for compounds, a missing umlaut (*Druckprufung* → *Druckprüfung*) or two swapped letters (*hijskraankuering* → *hijskraankeuring*).
- Trying *every* one-edit variant of a compound was measured too and is useless: with 340k-word dictionaries almost any variant splits into "known" parts, valid words included. Umlaut and swap variants are precise: all 3 compound typos found, 1 of 7 valid words hit.
- Now all 9 typos in the set get the right correction without any model.

**Guards** (`spelling/judge.py::decide`). Fixed rules decide what reaches the clerk:
1. A word that has a one-edit correction always stays "please check". The model cannot clear it, and it cannot turn it into an error either. Only the model's dismissals of other words reduce the noise.
2. A model correction is only shown if it is close to the original word: at most a third of its letters changed, so a short word cannot be "corrected" into an unrelated one.
3. A "typo" without a usable correction becomes "please check".

Guard 3 is tuned on the same 16 words it is evaluated on; the labelled set must grow before its threshold means much.

**Pipeline result** (what the clerk sees, `tests/llm_eval`, re-run 2026-12-09 with guard 1 applied to every verdict):

| Model | Typos let through | Typos as error | Typos as please check | Valid dismissed | Valid as please check | Valid as error | Time |
|---|---|---|---|---|---|---|---|
| none (dictionary only) | 0 / 9 | 0 | 9 | 0 / 7 | 7 | 0 | <0.1 s |
| qwen3:4b | 0 / 9 | 0 | 9 | 3 / 7 | 4 | 0 | ~7 s |
| **qwen3:8b** | 0 / 9 | 0 | 9 | 5 / 7 | 2 | 0 | ~8 s |
| gemma3:4b | 0 / 9 | 0 | 9 | 5 / 7 | 2 | 0 | ~10 s |

All nine typos in this set have a one-edit dictionary correction, so guard 1 keeps every one at "please check". The model's errors are no longer shown to the clerk as definite errors. Before guard 1 covered model verdicts, qwen3:4b confirmed 7 of 9 typos as errors and qwen3:8b 8 of 9, but it also made 2 and 1 false errors on valid terms. We chose the quieter behaviour: a clerk sees a wrong "error" as often as a right one, and a definite error with a wrong suggestion is worse than a question. The model still removes false alarms (4 to 5 of 7 dismissed with qwen3:8b and gemma3:4b). The "valid as please check" words are dictionary one-edit suggestions the model cannot dismiss: *onsite* → "Onside", *Flurförderzeuge* → "Flurfördrezeuge" (the letter-swap rule, a known trade-off). Adding such terms to the glossary is the fix a clerk would make. Sixteen words is a small set; it must grow from real clerk decisions before these numbers carry weight.

**Limit of the guards:** they protect a typo only when the dictionary knows a nearby word. A word with two errors, or one extra letter in a long compound (*certifcaatt*, *Druckbehälterprüffung*), has no dictionary match, and then the model decides alone; in a spot check `qwen3:4b` cleared 3 of 5 such typos and `qwen3:8b` 2 of 5. Forbidding the model to clear any word without a dictionary match would stop that, but valid technical terms would then always stay "please check" and the model would add almost nothing. A missed typo is cosmetic: no amount, VAT or PO decision depends on the model. Where the balance lies is the client's acceptable error margin, set per process.

## Alternatives considered

| Option | Why not (now) |
|---|---|
| LanguageTool (self-hosted, Java) | Strongest checker, and covers grammar too. It needs a Java runtime and large language data, so it runs as its own container next to the API, not inside it. Its free public API is for occasional manual use, not automated requests, so production would self-host it. Production candidate (see roadmap). |
| Hunspell via `spylls` / `phunspell` | Better morphology, but both are unmaintained (last releases 2022 and 2021). |
| Everything to the LLM | Costlier, less reproducible, and sends more data out. |

## Consequences

- The model never sees the whole invoice for the typo check, only single words with minimal context (ADR-0004).
- The step's quality is measurable on a labelled set: how many real typos are found, and how many false alarms are raised. That is the CI eval (ADR-0006).
- Clerk feedback ("not a typo") grows the glossary after review (ADR-0005).
- Bounded work per invoice: at most 1,000 distinct words are looked up (`TEXT_TOO_LONG_TO_CHECK` beyond that) and at most 25 unknown words are reported (`TOO_MANY_UNKNOWN_WORDS`); either way a person is asked to check the rest. The two-edit search, about 0.1 s per letter per language, runs only for words of up to 6 letters in the main language. Measured worst cases: about 3 s for 200 lines of distinct valid compounds, about 9 s for a note of 6-letter nonsense words.
- What counts as a word: text is normalised to one Unicode form first (a "ü" from a PDF can be two characters); all-caps words of up to 5 letters are acronyms and skipped, longer ones are checked; a word attached to a number ("Kallibratie-2") is checked, only the number is masked. Production needs a precomputed index (SymSpell) or LanguageTool, plus request limits at the gateway.

## Sources

- https://github.com/barrust/pyspellchecker (`nl`, `de`, `en` resources; release 0.9.1, 2026-10-10)
- https://dev.languagetool.org/public-http-api
- https://docs.ollama.com/capabilities/structured-outputs
