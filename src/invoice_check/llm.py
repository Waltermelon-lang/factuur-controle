"""Minimal client for any OpenAI-compatible chat-completions API.

The same code talks to Ollama locally, Scaleway in the hosted demo and Azure OpenAI
in production; only configuration changes (ADR-0004). The answer is constrained with
a JSON schema and validated again on our side: a schema guarantees the shape, not
the truth.
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

import httpx

from invoice_check.config import Settings


class LanguageModelError(RuntimeError):
    pass


class LanguageModel(Protocol):
    provider: str
    model: str

    def complete_json(
        self, messages: list[dict[str, str]], schema: dict[str, Any], name: str
    ) -> dict[str, Any]: ...


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OpenAICompatibleModel:
    def __init__(self, settings: Settings) -> None:
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self._url = settings.llm_base_url.rstrip("/") + "/chat/completions"
        self._timeout = settings.llm_timeout_seconds
        self._reasoning_effort = settings.llm_reasoning_effort or None
        self._headers = {"Content-Type": "application/json"}
        if settings.llm_api_key:
            self._headers["Authorization"] = f"Bearer {settings.llm_api_key}"

    def complete_json(
        self, messages: list[dict[str, str]], schema: dict[str, Any], name: str
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": name, "schema": schema, "strict": True},
            },
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        try:
            response = httpx.post(
                self._url, json=body, headers=self._headers, timeout=self._timeout
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return json.loads(_THINK.sub("", content).strip())
        # InvalidURL (a mistyped LLM_BASE_URL) is not an HTTPError; without it a
        # configuration typo would become a 500 instead of failing closed.
        except (
            httpx.HTTPError,
            httpx.InvalidURL,
            KeyError,
            IndexError,
            TypeError,
            json.JSONDecodeError,
        ) as exc:
            raise LanguageModelError(f"{type(exc).__name__}: {exc}") from exc
