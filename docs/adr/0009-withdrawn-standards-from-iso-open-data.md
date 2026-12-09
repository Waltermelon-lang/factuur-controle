# ADR-0009: Flag withdrawn ISO standards with a lookup in ISO Open Data

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

The typo check finds words that are spelled wrong. It cannot find text that is spelled right but is wrong. For a TIC company, the clearest case is a standard version that no longer applies: "NEN-EN-ISO 9001:2015" is spelled correctly, but ISO withdrew it when ISO 9001:2026 was published on 2026-09-16. ISO/IEC 17020:2012, the accreditation standard for inspection bodies themselves, was likewise replaced in 2026. Clients notice these things. Invoices in this sector cite norm codes, so the check looks at them. Which norm families the pilot's clients cite is not yet known and is a question for the client. The lookup covers the ISO, IEC and IWA references in ISO's open dataset, because that is the one source we could check against. EN and national norms such as NEN 3140 are not covered (see the module's header).

A language model cannot be trusted here: its knowledge stops at its training date, and it states outdated versions with confidence.

## Decision

A fixed rule, using ISO's own data:

- `scripts/build_iso_withdrawn.py` turns ISO's `iso_deliverables_metadata` dataset (about 82,000 records, updated daily) into `data/standards/iso_withdrawn.tsv`. That file holds every withdrawn reference that carries a year, plus the version(s) now in force: 26,527 rows, 786 KB.
- The script follows chains of withdrawn versions (ISO 9001:2008 → 2015 → 2026), and it ignores successors that are still drafts.
- `rules/standards.py` finds citations in the line descriptions and the note, in every reference form ISO's data uses (ISO, ISO/IEC, ISO/TS, ISO/IEC Guide, IEC, IWA, …), regardless of case and spacing, and with national or European prefixes (NEN-EN-ISO, DIN EN ISO). A test checks that every reference in the table can be cited and found. If a cited version is withdrawn, it reports `STANDARD_WITHDRAWN` with the replacement.
- Severity is **review**, not error. A withdrawn version can be legitimate during a transition period, and a national adoption can occasionally carry a different year from the ISO original.

## Alternatives considered

| Option | Why (not) |
|---|---|
| Ask the language model | Out-of-date knowledge, not reproducible, and invoice text would leave the system for a question a table answers exactly. |
| [`stdchecker`](https://github.com/emreture/stdchecker) (Python) | The only library found. It covers ASTM only and has been unmaintained since 2023. |
| NEN Connect / DIN Media | They cover NEN, DIN and EN standards too, but they are paid subscriptions and no public API was found. This is the production route for non-ISO standards. |
| Download the dataset at runtime | Always current, but it means an 80 MB download and a network dependency for every check. A table built by a script and checked into the repo is reproducible and reviewable. |
| Also flag unknown references (typos in a standard number) | Useful, but national adoption years make false alarms likely. Left out until it can be measured. |

## Consequences

- Positive: catches correctly spelled but outdated citations, the gap the dictionary cannot close, with no AI and nothing sent anywhere.
- Negative / risk: covers ISO-based references only, so `NEN 3140` and `DIN EN 13445` are not checked. The table is a snapshot and goes stale unless rebuilt (the build date is in its header).
- Needed for production: a scheduled rebuild (for example, a weekly CI job that opens a pull request when the table changes); NEN/DIN status from a licensed source; a per-customer list of agreed transition periods.

## Sources

- https://www.iso.org/open-data.html (dataset `iso_deliverables_metadata`, licence ODC-By v1.0, attribution sentence used verbatim in the table header)
- https://opendatacommons.org/licenses/by/1-0/
- `tests/test_standards.py`: citation forms, the shipped table (ISO 9001:2015 → ISO 9001:2026), and the chain/draft logic of the build script
