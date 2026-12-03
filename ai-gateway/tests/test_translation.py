"""Optional translation shares authentication and spending limits with analysis."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
import sqlite3
import threading
from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from mceg_ai_gateway.config import Config, Pricing
from mceg_ai_gateway.server import create_app
from mceg_ai_gateway.provider import translation_text


@pytest.fixture
def config(tmp_path):
    viewer = tmp_path / "trusted"
    viewer.mkdir()
    (viewer / "index.html").write_text("<html>Trusted viewer</html>")
    return Config(ledger_path=tmp_path / "usage.sqlite3", viewer_path=viewer,
                  api_key="translation-test-key-must-not-leak")


class Provider:
    def __init__(self, failure=None, complete=True, usage=None):
        self.failure, self.complete = failure, complete
        self.usage = usage or {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 50}
        self.calls = []

    async def respond(self, operation, content):
        self.calls.append((operation, content))
        if self.failure is not None:
            raise self.failure
        return {"answer": "与えられた温度でのモデル。MCEGKEEP0TOKEN",
                "model": "gpt-5.4-mini", "complete": self.complete, "usage": self.usage}

    async def translate(self, content):
        return await self.respond("translate", content)

    async def analyze(self, content):
        return await self.respond("analyze", content)

    async def close(self):
        pass


def payload(operation="translate", request_id=None):
    data = {"request_id": request_id or str(uuid4()), "language": "ja"}
    if operation == "translate":
        data["text"] = "A prescribed-temperature model. MCEGKEEP0TOKEN"
    else:
        data.update(question="Explain the model.", context={
            "format": "mceg_ai_context_v1", "target_id": "model", "model_id": "model",
            "nodes": [{"id": "model", "record": {"description": "A model."}}],
            "edges": [], "sources": [], "selections": [],
        })
    return data


def pair(client, app, config):
    response = client.post("/api/session", json={"code": app.state.bootstrap_code},
                           headers={"origin": config.origin})
    assert response.status_code == 200
    return {"origin": config.origin, "authorization": f"Bearer {response.json()['token']}"}


def test_translation_requires_session_and_same_origin(config):
    provider = Provider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        assert client.post("/api/translate", json=payload(), headers={"origin": config.origin}).status_code == 401
        headers = pair(client, app, config)
        for origin in (None, "null", "https://attacker.invalid", "http://localhost:8765"):
            changed = {key: value for key, value in headers.items() if key != "origin"}
            if origin is not None:
                changed["origin"] = origin
            response = client.post("/api/translate", json=payload(), headers=changed)
            assert response.status_code == 403
            assert response.json() == {"error": "invalid_origin"}
            assert "access-control-allow-origin" not in response.headers
    assert provider.calls == []


def test_translation_without_api_key_remains_disabled(config):
    config = replace(config, api_key=None)
    app = create_app(config)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/translate", json=payload(), headers=headers)
        assert response.status_code == 503
        assert response.json() == {"error": "api_key_missing"}


@pytest.mark.parametrize("mutation", [
    lambda data: data.update(context={"nodes": [{"private": "graph"}]}),
    lambda data: data.update(model="arbitrary-provider"),
    lambda data: data.update(history=[]),
    lambda data: data.update(request_id="not-a-uuid"),
    lambda data: data.update(request_id=None),
    lambda data: data.pop("text"),
    lambda data: data.update(text=None),
    lambda data: data.update(text=[]),
    lambda data: data.update(text=""),
    lambda data: data.update(text=" \n\t"),
    lambda data: data.update(text="x" * 32769),
    lambda data: data.update(language="en"),
    lambda data: data.pop("language"),
])
def test_translation_rejects_invalid_requests_before_spending(config, mutation):
    provider = Provider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        data = payload()
        mutation(data)
        response = client.post("/api/translate", json=data, headers=headers)
        assert response.status_code == 400
        assert response.json() == {"error": "invalid_request"}
        assert client.get("/api/status", headers=headers).json()["usage"]["reserved_usd"] == 0
    assert provider.calls == []


def test_translation_obeys_json_body_limit_without_silent_truncation(config):
    config = replace(config, max_input_bytes=1024)
    provider = Provider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        data = payload()
        data["text"] = "日" * 400
        response = client.post("/api/translate", json=data, headers=headers)
        assert response.status_code == 413
        assert response.json() == {"error": "request_too_large"}
        response = client.post("/api/translate", content="plain text",
                               headers={**headers, "content-type": "text/plain"})
        assert response.status_code == 400
    assert provider.calls == []


def test_translation_forwards_only_exact_prepared_text_and_reports_usage(config, caplog):
    provider = Provider()
    app = create_app(config, provider=provider)
    data = payload()
    data["text"] = "  Private passage.\n\nMCEGKEEP0TOKEN\nDo not alter `P_base`.  "
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/translate", json=data, headers=headers)
        assert response.status_code == 200
        result = response.json()
        assert result["request_id"] == data["request_id"]
        assert result["model"] == "gpt-5.4-mini"
        assert result["complete"] is True
        assert result["usage"] == provider.usage
        assert result["estimated_cost_usd"] == 0.000287
        assert result["budget"]["daily_usd"] == 0.000287
        assert result["budget"]["reserved_usd"] == 0
        assert provider.calls == [("translate", translation_text(data["text"]))]
        assert "context" not in result
        assert config.api_key not in response.text
    stored = config.ledger_path.read_bytes()
    for private in (config.api_key, data["text"], "Private passage.", result["answer"]):
        assert private.encode() not in stored
        assert private not in caplog.text
    with sqlite3.connect(config.ledger_path) as db:
        assert db.execute("SELECT status,input_tokens,cached_input_tokens,output_tokens FROM requests").fetchone() == (
            "complete", 100, 20, 50)


def test_maximum_translation_text_is_preserved(config):
    provider = Provider()
    app = create_app(config, provider=provider)
    data = payload()
    data["text"] = "x" * 32768
    with TestClient(app, base_url=config.origin) as client:
        response = client.post("/api/translate", json=data, headers=pair(client, app, config))
        assert response.status_code == 200
    assert provider.calls == [("translate", translation_text(data["text"]))]


def reference_context():
    return {"format": "mceg_translation_context_v1", "model_id": "model-1", "target_id": "model-1",
            "nodes": [{"id": "model-1", "type": "mathematical_model", "label": "Retained column",
                       "record": {"scope": "Private scope: full condensate retention."}}]}


def test_translation_context_is_forwarded_and_included_in_reservation(config, caplog):
    provider = Provider(failure=TimeoutError())
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        data = payload()
        client.post("/api/translate", json=data, headers=headers)
        initial = client.get("/api/status", headers=headers).json()["usage"]["reserved_usd"]
        data = {**payload(), "context": reference_context()}
        result = client.post("/api/translate", json=data, headers=headers)
        assert result.status_code == 504
        assert json.loads(provider.calls[-1][1]) == {"text": data["text"], "context": data["context"]}
        total = client.get("/api/status", headers=headers).json()["usage"]["reserved_usd"]
        assert total > initial * 2
    assert b"Private scope" not in config.ledger_path.read_bytes()
    assert "Private scope" not in caplog.text


@pytest.mark.parametrize("change", [
    {"format": "wrong"}, {"nodes": []}, {"nodes": [None]}, {"target_id": "absent"},
    {"model_id": []}, {"extra": "not accepted"},
    {"nodes": [{"id": "model-1", "type": "mathematical_model", "label": "model",
                "record": {"scope": "x" * 32768}}]},
])
def test_invalid_translation_context_never_calls_provider(config, change):
    provider = Provider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        data = {**payload(), "context": {**reference_context(), **change}}
        result = client.post("/api/translate", json=data, headers=pair(client, app, config))
        assert result.status_code == 400
    assert provider.calls == []


def test_partial_translation_is_marked_and_charged_from_reported_usage(config):
    provider = Provider(complete=False)
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/translate", json=payload(), headers=headers)
        assert response.status_code == 200
        assert response.json()["complete"] is False
        assert response.json()["answer"]
        assert response.json()["usage"] == provider.usage
        usage = client.get("/api/status", headers=headers).json()["usage"]
        assert usage["daily_usd"] == 0.000287
        assert usage["reserved_usd"] == 0


@pytest.mark.parametrize("first,second", [("translate", "analyze"), ("analyze", "translate")])
def test_request_identity_is_shared_with_analysis(config, first, second):
    provider = Provider()
    app = create_app(config, provider=provider)
    request_id = str(uuid4())
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        assert client.post(f"/api/{first}", json=payload(first, request_id), headers=headers).status_code == 200
        response = client.post(f"/api/{second}", json=payload(second, request_id), headers=headers)
        assert response.status_code == 409
        assert response.json() == {"error": "duplicate_request"}
    assert [operation for operation, _ in provider.calls] == [first]


@pytest.mark.parametrize("first,second", [("translate", "analyze"), ("analyze", "translate")])
def test_translation_and_analysis_share_the_daily_budget(config, first, second):
    config = replace(config, daily_budget_usd=Decimal("0.01"), max_output_tokens=1,
                     pricing=Pricing(input=Decimal(1), cached_input=Decimal(0), output=Decimal(0)))
    provider = Provider(usage={"input_tokens": 10000, "cached_input_tokens": 0, "output_tokens": 0})
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        assert client.post(f"/api/{first}", json=payload(first), headers=headers).status_code == 200
        response = client.post(f"/api/{second}", json=payload(second), headers=headers)
        assert response.status_code == 429
        assert response.json() == {"error": "budget_exceeded"}
    assert [operation for operation, _ in provider.calls] == [first]


@pytest.mark.parametrize("first,second", [("translate", "analyze"), ("analyze", "translate")])
def test_translation_and_analysis_share_concurrency_limit(config, first, second):
    started, release = threading.Event(), threading.Event()

    class WaitingProvider(Provider):
        async def respond(self, operation, content):
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            return await super().respond(operation, content)

    provider = WaitingProvider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client, ThreadPoolExecutor(max_workers=1) as pool:
        headers = pair(client, app, config)
        future = pool.submit(client.post, f"/api/{first}", json=payload(first), headers=headers)
        try:
            assert started.wait(5)
            response = client.post(f"/api/{second}", json=payload(second), headers=headers)
            assert response.status_code == 429
            assert response.json() == {"error": "busy"}
        finally:
            release.set()
        assert future.result(timeout=5).status_code == 200
    assert [operation for operation, _ in provider.calls] == [first]


def test_translation_timeout_keeps_reservation_without_retry_or_cross_endpoint_reuse(config, caplog):
    provider = Provider(failure=TimeoutError("private translation and key must not be exposed"))
    app = create_app(config, provider=provider)
    data = payload()
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/translate", json=data, headers=headers)
        assert response.status_code == 504
        assert response.json()["error"] == "provider_timeout"
        assert "private translation" not in response.text
        assert client.get("/api/status", headers=headers).json()["usage"]["reserved_usd"] > 0
        response = client.post("/api/analyze", json=payload("analyze", data["request_id"]), headers=headers)
        assert response.status_code == 409
        assert response.json() == {"error": "duplicate_request"}
    assert provider.calls == [("translate", translation_text(data["text"]))]
    assert "private translation" not in caplog.text
    with sqlite3.connect(config.ledger_path) as db:
        assert db.execute("SELECT status FROM requests").fetchone()[0] == "unknown"
