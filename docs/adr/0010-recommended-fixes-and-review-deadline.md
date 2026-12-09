# ADR-0010: Recommended fixes with a review window; after it, only typo findings pass, unchanged

- **Status:** Proposed
- **Date:** 2026-12-09

## Context

Today a finding tells the clerk what is wrong and, in most cases, what it should be: the expected amount, the valid VAT rates, an example of the customer's PO format, the replacement standard, or the typo correction (`messages.py`). That fix is only text. The clerk retypes it in the billing system, and the invoice waits until someone does.

Two things are not built:

1. A fix the billing system can apply with one click: the field, the current value and the proposed value.
2. What happens when nobody reviews a finding. If invoices wait indefinitely they pile up, and a late invoice is a compliance problem: in the Netherlands an invoice must be issued no later than the 15th of the month after the delivery (Belastingdienst).

The tool recommends a fix, a person can accept or reject it, and a recommendation nobody has reviewed after a set period (for example one week) counts as approved.

## Decision

**1. Every finding that has a fix carries it in a structured form**, next to the message: `{field, current, proposed, source}`, where `source` is `rule`, `customer_data`, `dictionary` or `model`. Fixes come from the same place as the finding: the model only proposes spelling corrections, never amounts, VAT or PO numbers (ADR-0001).

**2. A clerk accepts or rejects each fix**, with a reason when rejecting. The decision is stored with the check (ADR-0005).

**3. A review window per client, default 7 days.** The window always ends before the statutory deadline for issuing the invoice. A reminder goes out before the window expires.

**4. Deemed approval when the window expires, only where a wrong decision cannot change what the customer pays, and without changing the invoice.** Our proposal per finding type:

| Finding | Recommended fix | Source | When the window expires |
|---|---|---|---|
| `TYPO_SUSPECTED` | The dictionary's correction, one or two keystrokes away, if any | dictionary | **Deemed approved, text stays as written.** Applying the suggestion is not safe: in our measurement, valid terms got wrong suggestions (*Flurförderzeuge* → *Flurfördrezeuge*, *onsite* → *Onside*; ADR-0003). |
| `TYPO` | The model's correction, or the dictionary's two-keystroke one | model, dictionary | **Deemed approved, text stays as written.** `TYPO` only arises for a word with no dictionary word one keystroke away (`judge.py::decide`, guard 1), which is exactly where the model decides alone and is weakest (ADR-0003, "Limit of the guards"). |
| Amount mismatches (`LINE_TOTAL_`, `SUBTOTAL_`, `VAT_TOTAL_`, `TOTAL_MISMATCH`) | The recalculated value | rule | **Escalated, not approved.** The tool does not know which number is wrong (quantity, price or amount), and applying the fix changes what the customer pays. |
| VAT (`VAT_RATE_INVALID`, `VAT_RATE_NOT_ZERO`, exemption, reverse charge, buyer VAT number) | The valid rates, or what is missing | rule | **Escalated.** The right rate depends on the service delivered, and a wrong one is a tax error. |
| PO (`PO_MISSING`, `PO_FORMAT_INVALID`) | The required format and an example | customer data | **Escalated.** A PO number cannot be invented. |
| Customer (`CUSTOMER_UNKNOWN`, `CUSTOMER_MISMATCH`) | What to check | rule | **Escalated.** |
| `STANDARD_WITHDRAWN` | The replacement standard | ISO Open Data | **Escalated.** The old version can be intended, for example in a contract or a transition period. |
| `TOO_MANY_UNKNOWN_WORDS`, `TEXT_TOO_LONG_TO_CHECK`, `VAT_RATES_UNKNOWN_FOR_DATE`, `VAT_RULES_UNSUPPORTED` | None: part of the invoice was not checked | | **Escalated.** There is nothing to apply, and nobody has checked that part. |

So with today's evidence no fix is applied without a person: a deemed approval lets a cosmetic finding go out unchanged, nothing more. Applying fixes automatically is step 6.

"Escalated" means that a named owner (for example the finance lead) gets the open findings when the window expires. The billing system keeps the invoice on hold until a person decides; this service only reports, it holds no invoices.

**5. A deemed approval is recorded as such**: `decided_by: deadline`, not a clerk's name, so an audit can tell a reviewed fix from an unreviewed one.

**6. Later: confidence and impact replace the fixed table.** The table above is a starting point chosen by finding type. A better rule approves a fix, or a whole invoice, automatically when two things are both low:

- **The chance that the fix is wrong.** The tool would need a confidence per fix. A confidence only means something once it has been checked against outcomes: of the fixes given 95% confidence, were about 95 in 100 actually right? Neither our rules nor the model have such a figure today. The model's `confident` flag (ADR-0003) has not been measured against outcomes.
- **The damage if it is wrong**, in euros or in risk: a 1-cent rounding difference in the VAT total is not a wrong VAT rate on a €50,000 invoice, and a cosmetic typo is not a wrong PO number that gets the invoice refused.

Both come from data, not from choosing a threshold up front. That needs a real-world set of past decisions with their outcomes: which fixes clerks accepted or rejected, which deemed approvals were corrected later, and which invoices led to a credit note, a customer query or a tax correction. Steps 2 and 5 collect the first two; the rest has to come from the ERP.

The data is needed per finding type, and it takes volume: if *n* fixes of one type were all right, the error rate can still be up to about 3/*n* (95% confidence, the "rule of three"). Showing that fewer than 5% of a type's fixes are wrong takes about 60 reviewed fixes without a single mistake. Rare finding types may never get there and stay with a person. Until a type has enough data, the fixed table applies.

The client decides the window length, the owner for escalations, and whether any further finding type may be deemed approved.

## Alternatives considered

| Option | Why (not) |
|---|---|
| Deemed approval for every finding | Fewest blocked invoices. But after a week without review, amounts, VAT rates and PO numbers would change on a customer-facing financial document without anyone looking, and for amounts the tool cannot even tell which number is wrong. |
| No deadline: every finding waits for a person (today's behaviour, ADR-0001) | Safest, but unreviewed invoices pile up and can miss the statutory issue date. |
| A confidence threshold from day one | Without outcome data, a threshold is a guess, and an uncalibrated confidence looks precise while it is not. It becomes the rule once the data exists (step 6). |
| Apply fixes immediately, the clerk can undo them | Fast, but an undo nobody performs is the same as a deemed approval without a window. |

## Consequences

- This changes the rule that any finding rejects the invoice (ADR-0001, "fail closed"; `engine.py`): a typo finding no longer blocks the invoice for longer than the window. The check's own verdict does not change; the billing system releases the invoice after the window.
- Needs the audit store from ADR-0005, plus a job that expires windows and sends reminders and escalations. Today the service stores nothing and has no scheduler.
- How often fixes are deemed approved, rather than reviewed, is a measure of whether the clerks have time for the tool. If that share is high, the window or the staffing is wrong.
- Needed for production: notifications (e-mail or the billing system's task list), one owner per client, and the window as a per-client setting next to the customer rules (ADR-0005).

## Sources

- https://www.belastingdienst.nl/wps/wcm/connect/bldcontentnl/belastingdienst/zakelijk/btw/administratie_bijhouden/facturen_maken (issue the invoice no later than the 15th of the following month)
- https://ondernemersplein.overheid.nl/wetten-en-regels/facturen-maken-en-versturen/
- https://en.wikipedia.org/wiki/Rule_of_three_(statistics)
- `src/invoice_check/messages.py` (the fix each finding already states), `src/invoice_check/spelling/judge.py` (when `TYPO` arises), ADR-0003 (wrong suggestions on valid terms)
