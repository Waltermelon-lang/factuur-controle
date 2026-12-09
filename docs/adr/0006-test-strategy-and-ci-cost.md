# ADR-0006: Test strategy and cost-aware CI

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

The arithmetic must be exact. The language step is probabilistic, and every model call costs tokens.
Every change is tested without a model, so feedback is quick and costs nothing. The model is measured only when its inputs change, because every run costs tokens and its answers can vary between runs.

## Decision

**Layers, cheapest first; everything except the model evaluation runs on every push without a model.** 214 tests, about 4 seconds.

| Layer | What | Where | When |
|---|---|---|---|
| Unit | Rounding, VAT table and its change days, PO patterns, masking, dictionary helpers, the typo decision and its guards, the HTTP client to the model (with a fake transport) | `tests/test_*.py` | Every push / PR |
| Property-based (Hypothesis) | A consistent invoice always passes and one cent off always fails; whatever `recalculate` returns always passes | `tests/test_amounts.py` | Every push / PR |
| Contract | Every finding code: its `field`, its parameters and the clerk's message in English (Dutch for the formatting rules), with expected values written by hand, not generated from the code | `tests/test_contract.py` | Every push / PR |
| Examples | The five README invoices: verdict and finding codes | `tests/test_examples_and_api.py` | Every push / PR |
| Hardening | Input and resource boundaries: non-ASCII digits, oversized text, many unknown words, bad reference data, logging without invoice text | `tests/test_hardening.py` | Every push / PR |
| Injection | What untrusted text and model output can reach: only letters reach the model, a model that clears everything cannot approve, no markup in messages, no invisible characters in ids | `tests/test_injection.py` | Every push / PR |
| HTTP | Validation errors, charset, the recalculate endpoint, through FastAPI's TestClient | `tests/test_examples_and_api.py` | Every push / PR |
| Install and platforms | `pip install .` on Python 3.12–3.14; the uv path on macOS and Windows; the Docker images built and an invoice sent through them | `.github/workflows/ci.yml` | Every push / PR |
| Model evaluation | 16 labelled words through a real local model: none of the 9 typos may be let through, at most 30% false errors (the set covers typos near a dictionary word; see ADR-0003 for the limit) | `tests/llm_eval/` | **Only on merge to `main` when the model's inputs change** (`llm.py`, `spelling/**`, the glossary, the eval itself), plus manually |
| Mutation testing | mutmut changes the code in small ways (a `<` becomes `<=`, `i + 1` becomes `i + 2`) and checks that a test fails | `[tool.mutmut]` in `pyproject.toml` | On demand; about 2.5 minutes on Linux |

**Mutation testing (2026-12-08): 91% of 1,492 mutants caught** (the proposed gate and why it is not 100%: [mutation testing](../research/mutation-testing.md)). The rule for what may survive: in the amount, VAT, PO and standards rules only mutants that change no behaviour (for example the start value of a `sum` of Decimals). The other survivors change log wording, durations or keys of the model's JSON schema, where a test would only freeze the current text. Checking only which finding codes appear is not enough: the contract tests pin the field, the parameters and the message, so a wrong line number or a VAT rate's first or last day is caught.

**Cost control in the model evaluation:**

- Model: **Ollama on the GitHub Actions runner**, the same model as locally. No API key in CI, no token bill.
- Model weights cached with `actions/cache`, so they are downloaded once.
- `timeout-minutes` on the job, a fixed set of 16 cases, and `concurrency` with `cancel-in-progress`.
- Thresholds are pytest assertions in the tests themselves, not an eval tool's flag.

**Not automated:** the web form is tested by hand in a browser.

## Alternatives considered

| Option | Why not |
|---|---|
| LLM tests on every PR | Slow, and with a hosted API every commit costs money. |
| promptfoo / DeepEval | Good tools; promptfoo's GitHub Action does before/after comparisons on PRs. For one narrow task, a pytest suite with explicit thresholds is simpler and easier to explain. Revisit when there are more prompts. |
| Manual testing only | Not repeatable; prompt regressions stay invisible. |

## Sources

- https://promptfoo.dev/docs/integrations/ci-cd/ · https://promptfoo.dev/docs/configuration/caching/
- https://deepeval.com/docs/evaluation-unit-testing-in-ci-cd
- https://docs.github.com/actions/using-workflows/events-that-trigger-workflows
- https://mutmut.readthedocs.io/en/latest/ (mutmut 3.10.0, run in a Linux container)
