# ADR-0001: Deterministic rules for amounts, VAT and PO; AI only where language is ambiguous

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

The service checks a draft invoice for three things: amounts (line totals, subtotal, VAT, total), the PO number (present, and in the format the customer requires), and typos in Dutch, English and German text full of technical terms and standard codes.
A rejected invoice delays payment. An invoice wrongly approved costs money and trust. For a financial check the acceptable error margin is therefore small.

## Decision

- **Amounts:** fully deterministic, using `Decimal` with explicit rounding per line (half-up, to the cent).
- **VAT (core scope):**
  - Dutch rates 0 / 9 / 21 %, looked up in a table keyed by **invoice date**. Rates change: for example, accommodation moved from 9 % to 21 % on 2026-01-01.
  - *Exempt* is a separate state, not "0 %".
  - **EU B2B reverse charge** ("btw verlegd"), for example the Dutch entity invoicing a German business: no VAT charged, the reverse-charge statement present, and the customer's VAT ID present.
  - German domestic rates are on the roadmap.
- **PO number:** deterministic, from customer configuration (`po_required`, `po_pattern` as a regular expression, plus a human-readable example).
- **Typos:** the only place where language is genuinely ambiguous, so the only place an LLM gives a *judgement* (see ADR-0003). This applies to JSON input too: line descriptions are free text.
- **Fail closed:** if a check cannot run (model unreachable, unknown customer, unreadable input), the invoice is never silently approved. It is rejected, with a finding of severity `review` that tells the clerk what to check by hand.
- **The AI never approves.** The model can only add findings or mark candidates as false alarms. The verdict comes from the rule engine.

## Alternatives considered

| Option | Why not |
|---|---|
| Send the whole invoice to an LLM and ask "is this correct?" | Not reproducible, not explainable per error, can miscalculate, and sends more confidential data out than needed. |
| AI for the PO format ("does this look like a PO?") | The customer demands an exact format. That is configuration, not a guess. |
| No AI at all | Works for amounts and PO, but multilingual technical text gives too many false alarms (compounds, proper names). |

## Consequences

- Every finding has a stable code, a field, an expected value, an actual value, and a clerk-facing explanation (ADR-0008).
- The arithmetic is fully testable with unit and property-based tests.
- Without a model the service still works: the typo check falls back to the dictionary only, and its findings are `TYPO_SUSPECTED` with severity `review`.
- The interpretation that TIC services fall under the Dutch 21 % rate needs confirmation from a tax advisor for edge cases, for example medical lab testing, which may be exempt.

## Sources

- https://business.gov.nl/regulations/vat-rates-and-exemptions/
