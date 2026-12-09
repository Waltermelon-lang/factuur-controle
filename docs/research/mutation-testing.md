# Research: mutation-testing target

*Checked 2026-12-08. Measured on this repository with mutmut 3.10 in a Linux container (1,492 mutants).*

## What the score measures

mutmut makes one small change at a time (a mutant), for example `<` to `<=`, and runs the tests. A mutant that makes a test fail is **caught**. A mutant that every test still passes is **surviving**: the tests do not notice that change.

## Current status

| Scope | Rule | Status |
|---|---|---|
| Whole code base | The score is reported, not gated. No numeric threshold is set. | **91% caught** (1,492 mutants) |
| Rule modules: amounts, VAT, PO, customer, standards | Every surviving mutant is listed in the repository with its reason (equivalent, log text or schema key). No unexplained survivor. | Not yet recorded per module. This is the next step. |
| Spelling and the model | No mutation target. Measured by the evaluation in [ADR-0003](../adr/0003-spelling-dictionary-then-llm.md). | The model's answers cannot be made deterministic, so a mutation score says little about them. |

**Why no threshold yet.** A number such as 90% would need either a published benchmark or a per-module baseline to justify it. We have neither: no external benchmark was checked, and the per-module survivor lists do not exist yet. The per-module record comes first. A threshold can then be set from that record and written here with its source.

**Why the rule modules matter more than the total.** A surviving mutant in a rule can mean a wrong verdict on a real invoice, so each survivor there needs a written reason. A high total can hide a weak rule module.

## Why not 100%

- **Equivalent mutants.** Some changes cannot alter behaviour, for example a different start value of a sum that is added to anyway. Whether a mutant is equivalent cannot be decided automatically in general, so a tool cannot remove them for us.
- **Text-only mutants.** Log wording, durations and the keys of the model's JSON schema change no verdict. A test that pins them freezes wording, not behaviour, so we do not write one.
- **A 100% target invites quiet exclusions.** Chasing the last mutants produces tests that pin text, or exclusions that nobody reviews. A reviewed list of survivors with reasons is more honest, and it is what the rule above asks for.
