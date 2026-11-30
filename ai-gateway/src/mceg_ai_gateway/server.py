"""Authenticated loopback service for a fixed, trusted viewer bundle."""

import asyncio
from contextlib import asynccontextmanager
import json
import secrets
import time
from uuid import UUID

from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse
from starlette.requests import ClientDisconnect
from starlette.routing import Route

from .budget import BudgetError, Ledger
from .provider import (INPUT_OVERHEAD_TOKENS, TRANSLATION_INPUT_OVERHEAD_TOKENS,
                       OpenAIProvider, ProviderPreflightError,
                       ProviderResponseError, failure_details, request_text, translation_text)


def error(code, status=400):
    return JSONResponse({"error": code}, status_code=status)


def matches_secret(candidate, expected):
    try:
        return secrets.compare_digest(candidate.encode("ascii"), expected.encode("ascii"))
    except UnicodeError:
        return False


class RequestError(Exception):
    def __init__(self, code="invalid_request", status=400):
        self.code, self.status = code, status


async def read_json(request, limit):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise RequestError()

    async def read():
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > limit:
                raise RequestError("request_too_large", 413)
        return body

    def invalid_constant(value):
        raise ValueError("Invalid JSON constant.")

    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key.")
            result[key] = value
        return result

    try:
        body = await asyncio.wait_for(read(), timeout=10)
        value = json.loads(body, parse_constant=invalid_constant, object_pairs_hook=unique_keys)
    except RequestError:
        raise
    except (ValueError, RecursionError, TimeoutError, asyncio.TimeoutError, UnicodeError, ClientDisconnect):
        raise RequestError() from None
    if not isinstance(value, dict):
        raise RequestError()
    return value


def validate_request_id(request_id):
    try:
        if str(UUID(request_id)) != request_id:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise RequestError() from None


def validate_request(value):
    if set(value) != {"request_id", "question", "context", "language"}:
        raise RequestError()
    validate_request_id(value["request_id"])
    question = value["question"]
    if not isinstance(question, str) or not question.strip() or len(question) > 4000:
        raise RequestError()
    if value["language"] not in ("ja", "en"):
        raise RequestError()
    context = value["context"]
    if (not isinstance(context, dict)
            or set(context) != {"format", "target_id", "model_id", "nodes", "edges", "sources", "selections"}
            or context["format"] != "mceg_ai_context_v1"):
        raise RequestError()
    for name, maximum in (("nodes", 4000), ("edges", 12000), ("sources", 1000), ("selections", 4000)):
        records = context[name]
        if not isinstance(records, list) or len(records) > maximum or any(not isinstance(x, dict) for x in records):
            raise RequestError()
    ids = set()
    for node in context["nodes"]:
        identity = node.get("id")
        if not isinstance(identity, str) or not identity or len(identity) > 2048 or identity in ids:
            raise RequestError()
        ids.add(identity)
        if not isinstance(node.get("record"), dict):
            raise RequestError()
    if (not isinstance(context["target_id"], str) or context["target_id"] not in ids
            or (context["model_id"] is not None and context["model_id"] not in ids)):
        raise RequestError()
    if any(not isinstance(edge.get("source"), str) or edge["source"] not in ids
           or not isinstance(edge.get("target"), str) or edge["target"] not in ids
           for edge in context["edges"]):
        raise RequestError()
    return value


def validate_translation(value):
    if set(value) not in ({"request_id", "text", "language"}, {"request_id", "text", "language", "context"}):
        raise RequestError()
    validate_request_id(value["request_id"])
    if (value["language"] != "ja" or not isinstance(value["text"], str)
            or not value["text"].strip() or len(value["text"]) > 32768):
        raise RequestError()
    context = value.get("context")
    if context is not None:
        if (not isinstance(context, dict) or set(context) != {"format", "model_id", "target_id", "nodes"}
                or context["format"] != "mceg_translation_context_v1"
                or not isinstance(context["nodes"], list) or not 1 <= len(context["nodes"]) <= 128
                or len(json.dumps(context, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > 32768):
            raise RequestError()
        ids = set()
        for node in context["nodes"]:
            if (not isinstance(node, dict) or set(node) != {"id", "type", "label", "record"}
                    or any(not isinstance(node[key], str) for key in ("id", "type", "label"))
                    or not node["id"] or node["id"] in ids or not isinstance(node["record"], dict)):
                raise RequestError()
            ids.add(node["id"])
        if (not isinstance(context["target_id"], str) or context["target_id"] not in ids
                or (context["model_id"] is not None and
                    (not isinstance(context["model_id"], str) or context["model_id"] not in ids))):
            raise RequestError()
    return value


def validate_result(result):
    usage = result["usage"]
    names = {"input_tokens", "cached_input_tokens", "output_tokens"}
    if (set(usage) != names or any(type(usage[name]) is not int or usage[name] < 0 for name in names)
            or usage["cached_input_tokens"] > usage["input_tokens"]
            or not isinstance(result["answer"], str) or not isinstance(result["model"], str)):
        raise ValueError("Invalid provider response.")


class SecurityHeaders:
    def __init__(self, app, config):
        self.app, self.config = app, config

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {}
        for name, value in scope["headers"]:
            headers.setdefault(name.lower(), []).append(value)
        host = headers.get(b"host", [])
        if host != [self.config.host.encode("ascii")]:
            return await error("invalid_host", 403)(scope, receive, send)
        if scope["method"] == "POST":
            if headers.get(b"origin") != [self.config.origin.encode("ascii")]:
                return await error("invalid_origin", 403)(scope, receive, send)
        if len(headers.get(b"authorization", [])) > 1:
            return await error("unauthorized", 401)(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + [
                    (b"cache-control", b"no-store"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"content-security-policy", (
                        b"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                        b"font-src 'self' data:; img-src 'self' data:; "
                        b"connect-src 'self' https://api.crossref.org; "
                        b"base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'"
                    )),
                ]
            await send(message)
        await self.app(scope, receive, secured)


def create_app(config, provider=None, ledger=None, clock=time.monotonic):
    """Create a service; injected providers keep tests entirely offline."""
    root = config.viewer_path.resolve()
    if not (root / "index.html").is_file():
        raise ValueError("Viewer bundle missing. Build viewer and run tools/package_viewer.py before packaging.")
    assets = {}
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root):
            assets[path.relative_to(root).as_posix()] = path
    assets[""] = assets["index.html"]
    bootstrap = secrets.token_urlsafe(32)
    bootstrap_deadline = clock() + 600
    token = None
    token_deadline = 0
    owned_ledger = ledger is None
    ledger = ledger or Ledger(config)
    if provider is None and config.api_key:
        provider = OpenAIProvider(config)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if provider is not None:
                await provider.close()
            if owned_ledger:
                ledger.close()

    def authorized(request):
        candidate = request.headers.get("authorization", "")
        return (token is not None and clock() < token_deadline
                and matches_secret(candidate, f"Bearer {token}"))

    async def session(request):
        nonlocal bootstrap, token, token_deadline
        try:
            data = await read_json(request, 1024)
        except RequestError as exc:
            return error(exc.code, exc.status)
        code = data.get("code")
        if (set(data) != {"code"} or not isinstance(code, str) or bootstrap is None
                or clock() >= bootstrap_deadline or not matches_secret(code, bootstrap)):
            return error("invalid_bootstrap", 401)
        bootstrap = None
        app.state.bootstrap_code = None
        token = secrets.token_urlsafe(32)
        token_deadline = clock() + config.session_seconds
        return JSONResponse({"token": token})

    async def status(request):
        if not authorized(request):
            return error("unauthorized", 401)
        return JSONResponse({
            "enabled": provider is not None,
            "disable_reason": None if provider is not None else "api_key_missing",
            "model": config.model, "max_output_tokens": config.max_output_tokens,
            "max_input_bytes": config.max_input_bytes,
            "input_overhead_tokens": INPUT_OVERHEAD_TOKENS,
            "translation_input_overhead_tokens": TRANSLATION_INPUT_OVERHEAD_TOKENS,
            "daily_budget_usd": float(config.daily_budget_usd),
            "monthly_budget_usd": float(config.monthly_budget_usd),
            "usage": ledger.usage(), "pricing": config.pricing.public(),
        })

    async def generate(request):
        if not authorized(request):
            return error("unauthorized", 401)
        if provider is None:
            return error("api_key_missing", 503)
        translation = request.url.path == "/api/translate"
        try:
            value = await read_json(request, config.max_input_bytes)
            if translation:
                data = validate_translation(value)
                content = translation_text(data["text"], data.get("context"))
                overhead = TRANSLATION_INPUT_OVERHEAD_TOKENS
            else:
                data = validate_request(value)
                content = request_text(data["question"], data["context"], data["language"])
                overhead = INPUT_OVERHEAD_TOKENS
            ledger.reserve(data["request_id"], len(content.encode("utf-8")) + overhead)
        except RequestError as exc:
            return error(exc.code, exc.status)
        except BudgetError as exc:
            return error(exc.code, 429 if exc.code in ("busy", "budget_exceeded") else 409)
        except (ValueError, TypeError, RecursionError):
            return error("invalid_request")
        request_id = data["request_id"]
        try:
            # The SDK timeout limits individual transport operations; wait_for
            # also places a deadline on the complete provider call.
            call = provider.translate if translation else provider.analyze
            result = await asyncio.wait_for(call(content), timeout=60)
            try:
                validate_result(result)
            except (KeyError, AttributeError, TypeError, ValueError):
                raise ProviderResponseError() from None
            amount = ledger.settle(request_id, result["usage"])
            if not result["answer"].strip():
                return error("incomplete_response", 502)
            return JSONResponse({"request_id": request_id, "answer": result["answer"],
                                 "model": result["model"], "usage": result["usage"],
                                 "complete": result.get("complete") is True,
                                 "estimated_cost_usd": amount, "budget": ledger.usage()})
        except ProviderPreflightError as exc:
            ledger.reject(request_id)
            details = failure_details(exc)
            return JSONResponse(details, status_code=504 if details["error"] == "provider_timeout" else 502)
        except asyncio.CancelledError:
            ledger.unknown(request_id)
            raise
        except Exception as exc:
            # Never return exception strings: providers may include request
            # text, credentials, or other private content in diagnostic errors.
            ledger.unknown(request_id)
            details = failure_details(exc)
            return JSONResponse(details, status_code=504 if details["error"] == "provider_timeout" else 502)

    async def static(request):
        path = assets.get(request.path_params.get("path", ""))
        return FileResponse(path) if path else error("not_found", 404)

    app = Starlette(routes=[Route("/api/session", session, methods=["POST"]),
                           Route("/api/status", status, methods=["GET"]),
                           Route("/api/analyze", generate, methods=["POST"]),
                           Route("/api/translate", generate, methods=["POST"]),
                           Route("/{path:path}", static, methods=["GET"])], lifespan=lifespan)
    app.add_middleware(SecurityHeaders, config=config)
    app.state.bootstrap_code = bootstrap
    return app
