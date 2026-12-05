"""Gateway boundaries and billing lifecycle, using no external API calls."""

import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import threading
from types import SimpleNamespace
from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from mceg_ai_gateway.budget import BudgetError, Ledger, cost
from mceg_ai_gateway.config import Config, Pricing
from mceg_ai_gateway.provider import INPUT_OVERHEAD_TOKENS, OpenAIProvider, request_text
from mceg_ai_gateway.server import create_app


@pytest.fixture
def config(tmp_path):
    viewer = tmp_path / "trusted"
    viewer.mkdir()
    (viewer / "index.html").write_text('<html><script src="/assets/viewer.js"></script></html>')
    (viewer / "assets").mkdir()
    (viewer / "assets/viewer.js").write_text("/* trusted bundle */")
    return Config(ledger_path=tmp_path / "state/usage.sqlite3", viewer_path=viewer,
                  api_key="test-key-must-not-leak")


class FakeProvider:
    def __init__(self, failure=None, complete=True):
        self.calls = []
        self.failure, self.complete = failure, complete
        self.closed = False

    async def analyze(self, content):
        self.calls.append(content)
        if self.failure:
            raise self.failure
        return {"answer": "A cautious explanation [model](#node/model-1).",
                "model": "gpt-5.4-mini", "complete": self.complete,
                "usage": {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 50}}

    async def close(self):
        self.closed = True


def payload(**overrides):
    result = {"request_id": str(uuid4()), "question": "Explain the model.", "language": "en",
              "context": {"format": "mceg_ai_context_v1", "target_id": "model-1",
                          "model_id": "model-1", "nodes": [{"id": "model-1", "record": {"description": "A model."}}],
                          "edges": [], "sources": [], "selections": []}}
    result.update(overrides)
    return result


def pair(client, app, config):
    response = client.post("/api/session", json={"code": app.state.bootstrap_code},
                           headers={"origin": config.origin})
    assert response.status_code == 200
    return {"origin": config.origin, "authorization": f"Bearer {response.json()['token']}"}


def test_read_only_without_key_and_authenticated_status(config):
    config = replace(config, api_key=None)
    app = create_app(config)
    with TestClient(app, base_url=config.origin) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "script-src 'self'" in page.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        assert page.headers["referrer-policy"] == "no-referrer"
        assert client.get("/api/status").status_code == 401
        headers = pair(client, app, config)
        status = client.get("/api/status", headers=headers).json()
        assert status["enabled"] is False
        assert status["disable_reason"] == "api_key_missing"
        assert status["max_input_bytes"] == 512 * 1024
        assert status["pricing"]["input"] == 0.75
        assert status["input_overhead_tokens"] == INPUT_OVERHEAD_TOKENS
        assert client.post("/api/analyze", json=payload(), headers=headers).json() == {"error": "api_key_missing"}


def test_security_boundaries_and_one_use_session(config, tmp_path):
    provider = FakeProvider()
    untrusted = tmp_path / "untrusted.html"
    untrusted.write_text("<script>stealKey()</script>")
    (config.viewer_path / "linked.html").symlink_to(untrusted)
    app = create_app(config, provider=provider)
    code = app.state.bootstrap_code
    with TestClient(app, base_url=config.origin) as client:
        for origin in (None, "null", "https://attacker.invalid", "http://localhost:8765"):
            headers = {"origin": origin} if origin else {}
            response = client.post("/api/session", json={"code": code}, headers=headers)
            assert response.status_code == 403
            assert response.json()["error"] == "invalid_origin"
            assert "access-control-allow-origin" not in response.headers
        assert client.get("/", headers={"host": "attacker.invalid"}).status_code == 403
        assert client.get("/", headers={"host": "localhost:8765"}).status_code == 403
        assert client.post("/api/session", json={"code": "日本語"}, headers={"origin": config.origin}).status_code == 401
        assert client.post("/api/session", content='{"code":"\\ud800"}',
                           headers={"origin": config.origin, "content-type": "application/json"}).status_code == 401
        headers = pair(client, app, config)
        assert client.post("/api/session", json={"code": code}, headers={"origin": config.origin}).status_code == 401
        assert client.post("/api/analyze", json=payload(), headers={"origin": config.origin}).status_code == 401
        assert client.get("/untrusted.html").status_code == 404
        assert client.get("/linked.html").status_code == 404
        assert client.get("/%2e%2e/untrusted.html").status_code == 404
        assert client.get("/assets/viewer.js").status_code == 200
        assert client.post("/assets/viewer.js", headers=headers).status_code == 405
    assert provider.calls == []
    assert provider.closed


def test_bootstrap_and_bearer_expire(config):
    now = [0]
    app = create_app(config, provider=FakeProvider(), clock=lambda: now[0])
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        now[0] = config.session_seconds
        assert client.get("/api/status", headers=headers).status_code == 401
    app = create_app(config, provider=FakeProvider(), clock=lambda: now[0])
    with TestClient(app, base_url=config.origin) as client:
        now[0] += 600
        response = client.post("/api/session", json={"code": app.state.bootstrap_code}, headers={"origin": config.origin})
        assert response.status_code == 401


def test_success_cost_deduplication_and_no_content_storage(config, caplog):
    provider = FakeProvider()
    app = create_app(config, provider=provider)
    data = payload(question="Private question must not persist.")
    data["context"]["nodes"][0]["record"]["description"] = "Private scientific record."
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/analyze", json=data, headers=headers)
        assert response.status_code == 200
        result = response.json()
        assert result["request_id"] == data["request_id"]
        assert result["usage"] == {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 50}
        assert result["estimated_cost_usd"] == 0.000287
        assert result["budget"]["reserved_usd"] == 0
        assert client.post("/api/analyze", json=data, headers=headers).json() == {"error": "duplicate_request"}
        assert len(provider.calls) == 1
        projected = json.loads(provider.calls[0])["context"]
        assert projected["nodes"][0]["record"] == data["context"]["nodes"][0]["record"]
        assert projected["nodes"][0]["id"] == "N0"
        assert json.loads(provider.calls[0])["local_node_ids"]["N0"] == data["context"]["nodes"][0]["id"]
        assert config.api_key not in response.text
    stored = config.ledger_path.read_bytes()
    for private in (config.api_key, data["question"], "Private scientific record.", "A cautious explanation"):
        assert private.encode() not in stored
        assert private not in caplog.text


@pytest.mark.parametrize("failure,code,status", [(TimeoutError("secret timeout"), "provider_timeout", 504),
                                                 (RuntimeError("test-key-must-not-leak private question"), "provider_error", 502)])
def test_failure_keeps_reservation_and_does_not_retry(config, failure, code, status):
    provider = FakeProvider(failure=failure)
    app = create_app(config, provider=provider)
    data = payload()
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/analyze", json=data, headers=headers)
        assert response.status_code == status
        assert response.json() == {"error": code}
        assert client.get("/api/status", headers=headers).json()["usage"]["reserved_usd"] > 0
        assert client.post("/api/analyze", json=data, headers=headers).status_code == 409
        assert len(provider.calls) == 1
    with sqlite3.connect(config.ledger_path) as db:
        assert db.execute("SELECT status FROM requests").fetchone()[0] == "unknown"


def test_incomplete_response_is_settled_from_reported_usage(config):
    app = create_app(config, provider=FakeProvider(complete=False))
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/analyze", json=payload(), headers=headers)
        assert response.json()["complete"] is False
        assert response.json()["answer"]
        usage = client.get("/api/status", headers=headers).json()["usage"]
        assert usage["daily_usd"] > 0
        assert usage["reserved_usd"] == 0


def test_budget_rejected_before_provider_call(config):
    config = replace(config, daily_budget_usd=Decimal("0.000001"))
    provider = FakeProvider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        response = client.post("/api/analyze", json=payload(), headers=headers)
        assert response.status_code == 429
        assert response.json() == {"error": "budget_exceeded"}
        assert provider.calls == []


@pytest.mark.parametrize("mutation", [
    lambda data: data.update(model="arbitrary-provider"),
    lambda data: data.update(request_id="bad-id"),
    lambda data: data.update(question=" "),
    lambda data: data.update(question="x" * 4001),
    lambda data: data.update(language="xx"),
    lambda data: data["context"].update(target_id="absent"),
    lambda data: data["context"].update(model_id="absent"),
    lambda data: data["context"].update(nodes=[]),
    lambda data: data["context"]["nodes"].append(data["context"]["nodes"][0]),
    lambda data: data["context"]["edges"].append({"source": "model-1", "target": "missing"}),
])
def test_invalid_requests_never_reach_provider(config, mutation):
    provider = FakeProvider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = pair(client, app, config)
        data = payload()
        mutation(data)
        response = client.post("/api/analyze", json=data, headers=headers)
        assert response.status_code == 400
        assert response.json() == {"error": "invalid_request"}
    assert provider.calls == []


def test_json_bounds_and_malformed_input(config):
    config = replace(config, max_input_bytes=1024)
    provider = FakeProvider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client:
        headers = {**pair(client, app, config), "content-type": "application/json"}
        assert client.post("/api/analyze", content=b"x" * 1025, headers=headers).status_code == 413
        for body in ('{"a":NaN}', '{"a":1,"a":2}', 'null', '{broken', '[' * 2000):
            assert client.post("/api/analyze", content=body[:1024], headers=headers).status_code == 400
        assert client.post("/api/analyze", content="{}", headers={**headers, "content-type": "text/plain"}).status_code == 400
    assert provider.calls == []


def test_ledger_single_instance_pending_recovery_and_unknown_carry(config):
    now = [datetime(2026, 11, 29, tzinfo=timezone.utc)]
    ledger = Ledger(config, now=lambda: now[0])
    try:
        ledger.reserve("first", 100)
        with pytest.raises(sqlite3.OperationalError):
            Ledger(config)
        with pytest.raises(BudgetError) as failure:
            ledger.reserve("second", 100)
        assert failure.value.code == "busy"
        reserved = ledger.usage()["reserved_usd"]
    finally:
        ledger.close()
    now[0] = datetime(2026, 12, 1, tzinfo=timezone.utc)
    ledger = Ledger(config, now=lambda: now[0])
    try:
        assert ledger.usage()["reserved_usd"] == reserved
        assert ledger.db.execute("SELECT status FROM requests").fetchone()[0] == "unknown"
        ledger.reserve("second", 100)
        ledger.settle("second", {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 50})
        assert ledger.usage()["reserved_usd"] == reserved
        assert ledger.usage()["monthly_usd"] > 0
    finally:
        ledger.close()


def test_budget_exact_boundary_and_monthly_limit(config):
    amount = cost(config.pricing, 100, 0, config.max_output_tokens)
    exact = Decimal(amount) / Decimal(1_000_000)
    config = replace(config, monthly_budget_usd=exact, daily_budget_usd=Decimal(100))
    ledger = Ledger(config)
    try:
        ledger.reserve("first", 100)
        ledger.unknown("first")
        with pytest.raises(BudgetError) as failure:
            ledger.reserve("second", 0)
        assert failure.value.code == "budget_exceeded"
    finally:
        ledger.close()


def test_concurrent_requests_are_rejected_before_provider(config):
    started, release = threading.Event(), threading.Event()

    class WaitingProvider(FakeProvider):
        async def analyze(self, content):
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            return await super().analyze(content)

    provider = WaitingProvider()
    app = create_app(config, provider=provider)
    with TestClient(app, base_url=config.origin) as client, ThreadPoolExecutor(max_workers=1) as pool:
        headers = pair(client, app, config)
        future = pool.submit(client.post, "/api/analyze", json=payload(), headers=headers)
        try:
            assert started.wait(5)
            response = client.post("/api/analyze", json=payload(), headers=headers)
            assert response.status_code == 429
            assert response.json() == {"error": "busy"}
        finally:
            release.set()
        assert future.result(timeout=5).status_code == 200
    assert len(provider.calls) == 1


def test_cancelled_provider_call_retains_reservation(config):
    import httpx

    async def run():
        started = asyncio.Event()

        class WaitingProvider(FakeProvider):
            async def analyze(self, content):
                started.set()
                await asyncio.Event().wait()

        ledger = Ledger(config)
        app = create_app(config, provider=WaitingProvider(), ledger=ledger)
        try:
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url=config.origin) as client:
                    response = await client.post("/api/session", json={"code": app.state.bootstrap_code},
                                                 headers={"origin": config.origin})
                    headers = {"origin": config.origin, "authorization": f"Bearer {response.json()['token']}"}
                    task = asyncio.create_task(client.post("/api/analyze", json=payload(), headers=headers))
                    await asyncio.wait_for(started.wait(), timeout=5)
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    assert ledger.usage()["reserved_usd"] > 0
                    assert ledger.db.execute("SELECT status FROM requests").fetchone()[0] == "unknown"
        finally:
            ledger.close()
    asyncio.run(run())


def test_provider_contract_no_storage_tools_history_or_retries(config, monkeypatch):
    init = {}
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(output_text="answer", model="gpt-5.4-mini", status="completed",
                               metadata=kwargs["metadata"], instructions=kwargs["instructions"],
                               usage=SimpleNamespace(input_tokens=100, output_tokens=50,
                                                     input_tokens_details=SimpleNamespace(cached_tokens=20)))

    class Client:
        def __init__(self, **kwargs):
            init.update(kwargs)
            self.responses = SimpleNamespace(create=create)

        async def close(self):
            pass

    monkeypatch.setattr("mceg_ai_gateway.provider.AsyncOpenAI", Client)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://attacker.invalid")
    provider = OpenAIProvider(config)
    result = asyncio.run(provider.analyze(request_text("Explain the model.", payload()["context"], "en")))
    assert result["usage"]["cached_input_tokens"] == 20
    assert init["base_url"] == "https://api.openai.com/v1"
    assert init["max_retries"] == 0
    assert init["timeout"] == 60
    assert calls[0]["store"] is False
    assert calls[0]["max_output_tokens"] == 2048
    assert not ({"tools", "previous_response_id", "conversation"} & calls[0].keys())


def test_config_prices_and_missing_viewer(config):
    with pytest.raises(ValueError):
        Pricing(input=Decimal("NaN"))
    with pytest.raises(ValueError):
        Pricing(cached_input=Decimal(1))
    with pytest.raises(ValueError):
        replace(config, daily_budget_usd=Decimal("Infinity"))
    with pytest.raises(ValueError, match="Viewer bundle missing"):
        create_app(replace(config, viewer_path=config.viewer_path / "missing"))
    assert config.api_key not in repr(config)


def test_cli_requires_prices_for_unknown_model():
    from mceg_ai_gateway.__main__ import main
    with pytest.raises(SystemExit) as error:
        main(["--model", "unknown-model"])
    assert error.value.code == 2
    with pytest.raises(SystemExit) as error:
        main(["--model", "unknown-model", "--input-price", "", "--cached-input-price", "", "--output-price", ""])
    assert error.value.code == 2


def test_gpt54_cli_keeps_existing_budget_and_ledger_defaults(monkeypatch):
    import mceg_ai_gateway.__main__ as cli

    configurations = []
    listeners = []

    def create(config):
        configurations.append(config)
        return SimpleNamespace(state=SimpleNamespace(bootstrap_code="offline-test-code"))

    monkeypatch.setattr(cli, "create_app", create)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: listeners.append(options))
    monkeypatch.setenv("OPENAI_API_KEY", "offline-dummy-key")
    args = ["--model", "gpt-5.4", "--input-price", "2.50", "--cached-input-price", "0.25",
            "--output-price", "15.00", "--daily-budget", "1", "--monthly-budget", "5"]
    cli.main(args)
    config = configurations[0]
    assert config.model == "gpt-5.4"
    assert (config.pricing.input, config.pricing.cached_input, config.pricing.output) == (
        Decimal("2.5"), Decimal("0.25"), Decimal("15"))
    assert config.daily_budget_usd == 1 and config.monthly_budget_usd == 5
    assert config.ledger_path == cli.parser().parse_args([]).ledger
    assert listeners[0]["host"] == "127.0.0.1"
