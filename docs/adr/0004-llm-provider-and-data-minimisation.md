# ADR-0004: LLM provider per environment, and data minimisation

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

Real invoices are confidential and contain customer and personal data. The client must be able to see exactly what leaves its systems and reaches an external model.
The local version must cost nothing, and a production deployment needs a provider a client's data protection officer can sign off.

**Requirements for a provider:**

| # | Requirement |
|---|---|
| R1 | Processing in the EU |
| R2 | A written statement that inputs are not used for training |
| R3 | Free or very cheap for development and evaluation |
| R4 | Strict JSON-schema structured output |
| R5 | OpenAI-compatible API, so one adapter serves every provider |
| R6 | A production path with a data processing agreement |

## Decision

One adapter talks to an OpenAI-compatible chat API. The provider is chosen through configuration (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_REASONING_EFFORT`).

| Environment | Provider | Why |
|---|---|---|
| Local (built, default) | **Ollama**, local model | Free; nothing leaves the laptop. |
| Production (real invoices) | **Azure OpenAI, EU Data Zone**, under a DPA | No training, EU processing, the client's existing Microsoft contract. |

Further rules:

- **Data minimisation:** only flagged words with a few words of context go to the model, after masking party and customer names, e-mail addresses, URLs, IBANs, standard codes and anything containing a digit (amounts, dates, PO numbers). The model never sees the whole invoice on the typo path. Street addresses are not masked yet; they are not in the free-text fields the check reads. The one planned exception is PDF extraction (roadmap, see ADR-0007): the whole document goes to the model, so it is accepted only with a route that does not train on inputs, with a data processing agreement, and with a self-hosted vision-capable model for clients who forbid any external processor.
- **Transparency:** every API response contains `sent_to_model`, holding the literal payload or `null`. In production that payload is stored with each check in the audit trail (ADR-0005).
- **Kill switch:** `LLM_ENABLED=false`. Everything still works without a model: typo candidates become `TYPO_SUSPECTED` (severity `review`).
- **Per-check skip (`ai=false`):** a caller, or the web form's checkbox, can skip the model for one check. It can never enable a model the server does not have configured: the provider, endpoint and key come only from the server's configuration. `tests/test_examples_and_api.py` pins both halves.
- **Prompt injection:** only letter sequences reach the model (the flagged word and three words either side, after masking), JSON-encoded in a data field, never in the instructions; quotes, braces and markup cannot get through. Only schema-valid answers count, and the model can never approve: a model that clears every word still leaves the rule findings, and a word one keystroke from a dictionary word stays "please check" (ADR-0001, ADR-0003). `tests/test_injection.py` pins this with a stub model that clears everything. What injection cannot add beyond the model's own judgement is measured instead: see ADR-0003.

## Alternatives considered (checked 2026-12-08)

| Option | R1 EU | R2 no training | R3 cost | R4 schema | Notes |
|---|---|---|---|---|---|
| **Scaleway** | ✅ | ✅ | ✅ €0 | ✅ | Needs a card for the free tokens (€1 verification). Schema accuracy varies per model, so pick one and measure. |
| Mistral (EU endpoint) | ✅ | ⚠️ opt-out | ✅ | ✅ | Zero data retention only on request, at Mistral's discretion. |
| Vercel AI Gateway (EU, ZDR) | ✅ when pinned | ✅ only via providers with a ZDR agreement | ✅ | depends on model | Which providers qualify is unverified, and Vercel sits in the data path. |
| Azure OpenAI EU Data Zone | ✅ | ✅ | ⚠️ trial credit | ✅ | Heavy setup for a demo; the production target. |
| Groq (free) | ❌ US | ⚠️ not stated | ✅ | ✅ | Fails R1. |
| Gemini (free) | ? | ❌ | ✅ | ✅ | Terms forbid free use for apps serving EEA users. |
| GitHub Models | — | — | — | — | Retired on 2026-07-30. |
| **Self-hosted** (Ollama/vLLM on an EU GPU) | ✅ | ✅ | ❌ €0.5–2+/h | ✅ | Roadmap: worth it for high volume, or when a client allows no external processor at all. No code change needed, because it uses the same OpenAI-compatible adapter. |

Full comparison and sources: [`docs/research/llm-providers.md`](../research/llm-providers.md).

## Consequences

- For every environment we can state exactly what happens to data sent to the model.
- Presidio is the production upgrade for masking. It is English-only out of the box; Dutch and German need extra models and configuration.

## Sources

- https://www.scaleway.com/en/docs/generative-apis/reference-content/data-privacy/
- https://scaleway.com/en/docs/generative-apis/faq
- https://www.scaleway.com/en/docs/generative-apis/how-to/use-structured-outputs/
- https://docs.mistral.ai/inference/regional-inference · https://docs.mistral.ai/admin/monitor-comply/zero-data-retention
- https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/openai/data-privacy
