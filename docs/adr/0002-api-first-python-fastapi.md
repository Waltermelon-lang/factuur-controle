# ADR-0002: API-first in Python (3.12–3.14) + FastAPI; Next.js as a thin demo client

- **Status:** Proposed
- **Date:** 2026-12-08

## Context

The client needs to run and test the check locally, on a laptop, before any production decision. In production the check is called from a billing system, an ERP or a (low-code) business application, not from our own UI.
The reviewers install and run it on their own laptops ("We moeten de applicatie op onze eigen laptop kunnen starten"), on macOS, Windows or Linux, in an environment we cannot see. A hosted demo is optional.

## Decision

- **Core:** Python + FastAPI + Pydantic v2. All logic lives in the API, and the OpenAPI contract (`/docs`) is the integration agreement.
- **Python version:** 3.12–3.14 supported (`requires-python = ">=3.12,<3.15"`), and CI tests all three. The Docker image runs 3.14.
  - Not 3.15: `presidio-analyzer` (roadmap, PII masking) requires `<3.15`.
  - Not 3.14-only: reviewers' laptops often still have 3.12.
- **Tooling:** **uv** is the documented primary path (`uv run …` installs the right Python and the locked dependencies). A one-line **pip** fallback works from the same `pyproject.toml`, and CI checks that path on 3.12. Lint and format with ruff, types with pyright, tests with pytest + Hypothesis.
- **Demo UI:** Next.js (App Router, TypeScript, Tailwind, shadcn/ui, npm) as a thin client with no business logic. Any other client (ERP, Mendix app, n8n flow) calls the same endpoints.
- **No hosted demo.** The pilot runs locally at no hosting cost. The API image is the starting point for a production deployment.
- **Local, two equal paths:**
  - **Docker Compose** (`docker compose up --build`): API and web form in one command, the same Linux image on every laptop, no Python or Node needed. Images follow uv's Docker guide and the Next.js standalone example; the API runs as a non-root user with a health check.
  - **uv** (or pip) for the API, plus optionally `npm run dev` for the form, for reviewers without Docker.
- **Ollama stays outside Docker.** It is optional; the app works without a model. Inside Docker on macOS it gets no GPU acceleration, so the container calls Ollama on the host (`host.docker.internal`).
- The same API image is the starting point for production (e.g. Azure Container Apps).
- **Language:** code, API fields, docs and commit messages in English. Clerk-facing messages in Dutch by default (ADR-0008).

## Alternatives considered

| Option | Why not (now) |
|---|---|
| TypeScript end to end (Next.js API routes) | One language, but the role asks for Python, and Python's NLP and PII tooling (spaCy, Presidio) is stronger. |
| FastAPI serving a plain HTML page | Fewer moving parts, but a weaker demo. Second fallback. |
| pip + requirements.txt only | No extra tool, but no lockfile, and reviewers must already have a matching Python. Kept as the fallback path. |
| Poetry | Mature, but slower than uv and does not manage the Python version itself. |
| Native install only (no Docker) | Fewer moving parts, and kept as the uv/pip path. But reviewers' machines differ in shell (bash, zsh, PowerShell), console encoding and Python version; a container removes that variance. |
| Ollama inside Compose | Truly one command, but no GPU on macOS (very slow) and a 2.5 GB model pulled into a volume. Native Ollama is the better experience. |

## Consequences

- Docker Desktop is a large install; reviewers without it use uv. CI builds both images so the Docker path cannot silently break.

## Sources

- https://pypi.org/project/presidio-analyzer/ (`requires_python: <3.15,>=3.11`)
- https://docs.astral.sh/uv/guides/integration/docker/
- https://github.com/vercel/next.js/tree/canary/examples/with-docker
