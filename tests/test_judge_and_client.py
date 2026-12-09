"""Boundaries of the typo decision, and the HTTP client the model is called through."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from invoice_check.config import Settings
from invoice_check.llm import LanguageModelError, OpenAICompatibleModel
from invoice_check.spelling.dictionary import Candidate
from invoice_check.spelling.judge import (
    Judgement,
    decide,
    max_suggestion_distance,
    response_schema,
)


def candidate(
    word: str = "kallibratie", suggestion: str | None = "kalibratie", distance: int | None = 1
) -> Candidate:
    return Candidate(word, "lines[0].description", "", "nl", suggestion, distance)


def typo(suggestion: str | None) -> Judgement:
    return Judgement(id="c0", is_typo=True, suggestion=suggestion, confident=True)


def test_model_suggestion_wins_over_the_dictionary_when_plausible() -> None:
    # Two keystrokes from the dictionary word, so guard 1 does not apply.
    finding = decide(candidate(suggestion="kalibratie", distance=2), typo("kalibraties"))
    assert finding is not None and (finding.code, finding.suggestion) == ("TYPO", "kalibraties")


def test_one_keystroke_from_a_known_word_stays_please_check_even_if_the_model_is_sure() -> None:
    """Guard 1: a confident "typo" one keystroke away is not escalated to an error."""
    finding = decide(
        candidate("Werkzaamheiden", "Werkzaamheden", distance=1), typo("Werkzaamheden")
    )
    assert finding is not None and (finding.code, finding.suggestion) == (
        "TYPO_SUSPECTED",
        "Werkzaamheden",
    )


def test_suggestion_distance_limit_is_inclusive() -> None:
    word = "abcdefghi"  # 9 letters: at most 3 edits
    at_limit = "abcdefXYZ"
    beyond = "abcdeWXYZ"
    assert max_suggestion_distance(word) == 3
    kept = decide(candidate(word, suggestion=None, distance=None), typo(at_limit))
    dropped = decide(candidate(word, suggestion=None, distance=None), typo(beyond))
    assert kept is not None and (kept.code, kept.suggestion) == ("TYPO", at_limit)
    assert dropped is not None and (dropped.code, dropped.suggestion) == ("TYPO_SUSPECTED", None)


@pytest.mark.parametrize(("word", "limit"), [("Stk", 1), ("abcdef", 2), ("kallibratie", 3)])
def test_suggestion_distance_scales_with_word_length(word: str, limit: int) -> None:
    assert max_suggestion_distance(word) == limit


def test_short_word_cannot_be_corrected_into_an_unrelated_word() -> None:
    finding = decide(candidate("Stk", suggestion=None, distance=None), typo("Uur"))
    assert finding is not None and (finding.code, finding.suggestion) == ("TYPO_SUSPECTED", None)


def test_response_schema_pins_count_ids_and_fields() -> None:
    schema = response_schema(2)
    items = schema["properties"]["judgements"]
    assert (items["minItems"], items["maxItems"]) == (2, 2)
    item = items["items"]
    assert item["properties"]["id"] == {"type": "string", "enum": ["c0", "c1"]}
    assert item["required"] == ["id", "is_typo", "suggestion", "confident"]
    assert item["additionalProperties"] is False and schema["additionalProperties"] is False
    assert schema["required"] == ["judgements"]


# --- the HTTP client: what goes over the wire, and how failures surface ---------------


class FakePost:
    def __init__(self, response: httpx.Response | Exception) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, **kwargs: Any) -> httpx.Response:
        self.calls.append({"url": url, **kwargs})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def reply(content: str, status: int = 200) -> httpx.Response:
    request = httpx.Request("POST", "http://model/v1/chat/completions")
    body = {"choices": [{"message": {"content": content}}]}
    return httpx.Response(status, json=body, request=request)


def client(**settings: Any) -> OpenAICompatibleModel:
    return OpenAICompatibleModel(Settings(llm_base_url="http://model/v1/", **settings))


def test_request_body_and_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakePost(reply('{"ok": true}'))
    monkeypatch.setattr(httpx, "post", fake)
    schema = {"type": "object"}
    assert client(llm_api_key="secret", llm_model="m1").complete_json(
        [{"role": "user", "content": "hi"}], schema, name="n"
    ) == {"ok": True}
    [call] = fake.calls
    assert call["url"] == "http://model/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer secret"
    assert call["json"] == {
        "model": "m1",
        "messages": [{"role": "user", "content": "hi"}],
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "n", "schema": schema, "strict": True},
        },
        "reasoning_effort": "none",
    }
    assert call["timeout"] == 30.0


def test_no_key_no_auth_header_and_no_reasoning_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakePost(reply("{}"))
    monkeypatch.setattr(httpx, "post", fake)
    client(llm_reasoning_effort="").complete_json([], {}, name="n")
    assert "Authorization" not in fake.calls[0]["headers"]
    assert "reasoning_effort" not in fake.calls[0]["json"]


def test_thinking_block_is_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "post", FakePost(reply('<think>\nhmm {"x":1}\n</think>\n{"a": 1}')))
    assert client().complete_json([], {}, name="n") == {"a": 1}


@pytest.mark.parametrize(
    "response",
    [
        reply("{}", status=500),
        reply("not json"),
        httpx.Response(200, json={"choices": []}, request=httpx.Request("POST", "http://m")),
        httpx.ConnectTimeout("timed out"),
    ],
    ids=["http 500", "not json", "no choices", "timeout"],
)
def test_failures_become_language_model_errors(
    response: httpx.Response | Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(httpx, "post", FakePost(response))
    with pytest.raises(LanguageModelError):
        client().complete_json([], {}, name="n")


def test_api_key_never_appears_in_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "post", FakePost(reply("{}", status=401)))
    with pytest.raises(LanguageModelError) as error:
        client(llm_api_key="sk-secret-123").complete_json([], {}, name="n")
    assert "sk-secret-123" not in str(error.value)
    json.dumps(str(error.value))  # loggable as is


def test_mistyped_base_url_fails_closed() -> None:
    model = OpenAICompatibleModel(Settings(llm_base_url="http://localhost:port/v1"))
    with pytest.raises(LanguageModelError, match="InvalidURL"):
        model.complete_json([], {}, name="n")
