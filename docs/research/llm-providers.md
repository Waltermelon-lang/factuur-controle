# Research: hosted LLM providers

*Checked 2026-12-08 against official documentation. Only the local Ollama models were run; no hosted provider was built (the pilot asks for a local version). This is the evidence for the production choice in ADR-0004.*
*`?` = not confirmed on an official page.*

**What the model does here:** for 1–10 flagged words in NL/EN/DE invoice text, judge whether each is a real typo, and answer in strict JSON. (PDF extraction is on the roadmap.) 

## Requirements

| # | Requirement | Why |
|---|---|---|
| R1 | Processing in the EU | Confidentiality; the client is in NL/DE |
| R2 | A written statement that inputs are not used for training | Our "what goes to the model" statement must be true |
| R3 | Free or very cheap | Development and evaluation |
| R4 | Strict JSON-schema output | Answers must be machine-validated |
| R5 | OpenAI-compatible API | One adapter; the provider is a configuration value |
| R6 | A production path with a DPA | Production story |

## Comparison

| Provider | R1 EU | R2 no training | R3 cost | Card | R4 schema | R5 OpenAI | Notes |
|---|---|---|---|---|---|---|---|
| **Scaleway Generative APIs** | ✅ EU data centres (Paris) | ✅ not used for training; not accessible to model creators | €0 (1M free tokens) | needed for free tokens (€1 check) | ✅ all models (accuracy varies) | ✅ | Best free EU option for fictional data |
| Mistral (pay-as-you-go, `api.eu.mistral.ai`) | ✅ | ⚠️ opt-out; ZDR on request (discretionary) | ~€1–5 prepaid (minimum ?) | ✅ | ✅ strict | ✅ | Fallback |
| Vercel AI Gateway | ✅ when region pinned | ✅ only via ZDR-agreement providers (which ones ?) | pay per use | on Pro | model-dependent | ✅ | Vercel in the data path |
| Azure OpenAI EU Data Zone | ✅ | ✅ (flagged prompts may be reviewed by EEA staff) | $200 trial credit (coverage ?) | ✅ + phone | ✅ | ✅ | Production target |
| Groq (free) | ❌ US | ⚠️ not stated; ZDR toggle | €0 | no | ✅ strict | ✅ | Fails R1 |
| Cerebras | ❌ | ⚠️ "not retained" | $5 trial / 30 days | ? | ✅ | ⚠️ | Fails R1 |
| Cloudflare Workers AI | ? | ✅ | €0 (daily allowance) | ? | ⚠️ can fail | ✅ | |
| Google Gemini (free) | ? | ❌ | €0 | no | ✅ | ✅ | Terms: paid tier only for apps serving EEA users |
| OpenRouter `:free` | ❌ | ⚠️ upstream may train | €0 | no | ❌ no suitable free model | ✅ | |
| GitHub Models | — | — | — | — | — | — | Retired on 2026-07-30 |
| Self-hosted (Ollama/vLLM, EU GPU) | ✅ | ✅ | ~€0.5–2+/h GPU | — | ✅ | ✅ | Roadmap: high volume or no external processor allowed |

## Claude and the cloud routes (checked 2026-12-08)

**Model per route.** The task is one word judged with three words of context, answered as strict JSON. The smallest current model is the default; a larger model is only worth its price if the evaluation set shows a gain. Reasoning effort is `none` in our client today; a medium setting is a hypothesis until the evaluation measures it.

| Route | Data location | Training on inputs | Retention | Processor / agreement | Structured output | Model for this task | Price per 1M tokens (in / out) | Notes |
|---|---|---|---|---|---|---|---|---|
| **Anthropic API, direct** | US by default; no EU option | ✅ not used by default (Commercial Terms) | ✅ ZDR available, enabled per organisation via sales; some features excluded | Anthropic, DPA | ✅ `output_config.format` (native); OpenAI-compatible layer accepts `json_schema` | `claude-haiku-5-5` | $0.10 / $0.50 up to 100K-token prompts ¹ | No EU processing, so fails R1 |
| **Claude on Microsoft Foundry** | Global Standard or US Data Zone only | ✅ per Anthropic terms ² | Hosted on Azure or on Anthropic infrastructure (may leave the Azure region) ² | Anthropic is independent processor ² | ✅ per Anthropic docs ² | `claude-haiku-5-5` (Global Standard) | not verified | Fails R1 for EU data today; EU residency is "coming" per secondary sources only |
| **Claude on Amazon Bedrock, EU** | EU cross-region profile `eu.anthropic.claude-haiku-5-5` (for Sonnet 5.5 the card shows no in-region EU availability, only the profile; Haiku not checked) | ✅ AWS and Anthropic terms ³ | Per AWS terms ³ (not checked) | AWS, existing client agreement possible | ✅ via `output_config.format` on the Messages API; **not** Chat Completions ⁴ | `eu.anthropic.claude-haiku-5-5` | ~$0.11 / $0.55 (EU profile, secondary source) ⁵ | Needs a Messages-API adapter, not the OpenAI-style client |
| **Azure OpenAI, EU Data Zone** | EU Data Zone | ✅ per Microsoft terms ⁶ | Per Microsoft terms; flagged prompts may be reviewed by EEA staff ⁶ | Microsoft, existing client agreement | ✅ (already in the OpenAI-compatible client) | smallest current OpenAI model in the EU Data Zone; **name and price to confirm on Microsoft's model list** | not verified (sources conflict) | Production target; the OpenAI-compatible client needs no change |
| **Self-hosted, EU GPU** | Our or the client's infrastructure | ✅ no external processor | ✅ we control it | Client's own | ✅ (Ollama JSON schema) | `qwen3:8b` (measured: better than 4b on both rates) | ~€0.5–2+/h GPU | For high volume or where no external processor is allowed |

Notes:
1. Anthropic pricing page and launch post, `claude-haiku-5-5`. Opus 5.5 is listed at $4 / $20 by the launch post and recent sources, but an older version of the pricing page shows $5 / $25: confirm before quoting. Source: https://platform.claude.com/docs/en/about-claude/pricing
2. Microsoft Learn, Claude in Foundry (hosting comparison and data privacy pages). Source: https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/claude-models-hosting-comparison
3. AWS Bedrock documentation; checked via the model API compatibility table and the Sonnet 5.5 model card. Sources: https://docs.aws.amazon.com/bedrock/latest/userguide/models-api-compatibility.html · https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-5.md
4. The Chat Completions API does not list Claude models on Bedrock. Source: https://docs.aws.amazon.com/bedrock/latest/userguide/models-api-compatibility.html
5. Third-party price aggregator only; confirm on AWS's pricing page. Source: https://modelavailability.com/models/anthropic/claude-haiku-5-5
6. Azure OpenAI data privacy page (cited in ADR-0004). Source: https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/openai/data-privacy

**Cost per check (estimate, not measured).** Assumed: 800 input tokens (prompt, schema, 10 flagged words with context) and 200 output tokens per check. Haiku direct ≈ $0.0002 per check; Opus 5.5 ≈ $0.007; Haiku on Bedrock EU ≈ $0.0002. The token counts need measuring from `sent_to_model` before any client quote.

**Decision principle: price is not the deciding factor.** A check costs well under a cent even on the largest model, so the model's price matters little next to developer time, clerk review time and cloud hosting. At an assumed 10,000 checks per month, Haiku direct is about $2 and Opus about $72 in model fees, which is noise for a client. So the choice follows measured quality on the evaluation set (false alarms, let-throughs), then throughput and rate limits, then price as a tie-breaker. In the production pipeline the check runs automatically and a clerk only sees flagged invoices afterwards, so per-check latency matters little; throughput, retries on rate limits, and failing closed when the model is unavailable matter more. The interactive demo still waits for the answer, so latency matters there. A batch interface (Anthropic offers one at a discount; terms not verified here) would fit the pipeline. A larger model is only worth its price if it measures better; the evaluation decides, not the model's size. Cost should be revisited if volume grows by orders of magnitude or if the task grows to whole documents (PDF mapping, ADR-0007).

## PDF input (checked 2026-12-09, for ADR-0007 tier 3)

| Route | Pages seen by the model | Limits | Inputs | Training / retention | Notes |
|---|---|---|---|---|---|
| **Anthropic API (direct)** | Each page as an image plus its extracted text | 128 MB; 600 pages (100 when the context window is under 1M tokens); no encrypted PDFs | URL, base64, Files API `file_id` | Zero-data-retention eligible, but covered models are excluded. No statement on training on PDF content. | Cost: 1,500–3,000 text tokens and at most 1,568 image tokens per page. |
| **Claude on Bedrock** | As above | As above | Base64 only | Per AWS terms (not checked) | The English page lists Bedrock as base64-only. Our earlier note about text-only Converse mode came from a translated page and is unverified. |
| **Claude on Foundry** | As above | As above | `file_id` only with a "Hosted on Anthropic" deployment | Not checked | |
| **OpenAI API** | Text and page images | 50 MB per file and per request; no page limit stated | base64, `file_id`, URL (Responses API) | Not stated on the page | `detail` controls page images; `auto` means high on GPT-5.6 and later, low on earlier models. No per-page token estimate. |
| **Azure OpenAI EU Data Zone** | Not checked | Not checked | Not checked | Not checked | Open: the production route for tier 3 is unverified. |

Sources: [Anthropic PDF support](https://platform.claude.com/docs/en/build-with-claude/pdf-support.md) (no last-updated date shown); [OpenAI File inputs](https://developers.openai.com/api/docs/guides/pdf-files) (no last-updated date shown).

**Not yet verified:** Azure OpenAI model names and prices (search results conflicted and included unverified model names); the Foundry EU Data Zone for OpenAI models; reasoning-effort settings per route; Azure PDF or image input in the EU Data Zone; which self-hosted models accept images; scanned-PDF quality on any route.

## Sources

- Scaleway: https://www.scaleway.com/en/docs/generative-apis/reference-content/data-privacy/ · https://scaleway.com/en/docs/generative-apis/faq · https://www.scaleway.com/en/docs/generative-apis/how-to/use-structured-outputs/ · https://www.scaleway.com/en/generative-apis-signup/
- Mistral: https://docs.mistral.ai/inference/regional-inference · https://docs.mistral.ai/admin/monitor-comply/zero-data-retention · https://help.mistral.ai/en/articles/323757-do-you-use-my-user-data-to-train-your-artificial-intelligence-models · https://docs.mistral.ai/deployment/laplateforme/tier/
- Vercel AI Gateway: https://vercel.com/docs/ai-gateway/security-and-compliance/regional-inference · https://vercel.com/docs/ai-gateway/security-and-compliance/zdr
- Azure OpenAI: https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/openai/data-privacy
- Groq: https://console.groq.com/docs/your-data · https://console.groq.com/docs/structured-outputs
- Cerebras: https://inference-docs.cerebras.ai/support/rate-limits · https://cerebras.ai/privacy-policy
- Cloudflare: https://developers.cloudflare.com/workers-ai/platform/data-usage/ · https://developers.cloudflare.com/workers-ai/features/json-mode/
- Gemini: https://aistudio.google.com/docs/terms
- OpenRouter: https://openrouter.ai/docs/guides/privacy/data-collection
- GitHub Models: https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models
