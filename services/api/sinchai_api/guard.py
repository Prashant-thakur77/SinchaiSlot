"""Keeps the API standing.

* a request that makes no sense gets a 4xx and one plain sentence, never a stack trace
* a database that is busy or gone is tried again, then answered with a 503 and Retry-After
* a request body is size-checked before it is read into memory
* one failed step of a background task is logged and the task goes on

Unexpected errors are always logged under "sinchai"; the tests fail when that log is not empty.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import AfterValidator, Field, ValidationError
from sqlalchemy import exc as sa

log = logging.getLogger("sinchai.api")

MAX_BODY = 9_000_000  # bytes; a 6 MB photo of a soil card in base64
MAX_NUMBER = 1e9
BUSY = (sa.OperationalError, sa.InterfaceError, sa.InternalError, sa.TimeoutError, sa.DisconnectionError,
        sa.PendingRollbackError)


class Busy(Exception):
    """Nothing is wrong with the request, but it cannot be served right now."""


# ---------------------------------------------------------------- input types

def time_of_day(v: str) -> str:
    h, _, m = v.partition(":")
    if not (len(v) == 5 and v.isascii() and h.isdigit() and m.isdigit() and int(h) < 24 and int(m) < 60):
        raise ValueError("must be a time of day such as 13:45")
    return v


def day(v: str) -> str:
    try:
        ok = date.fromisoformat(v).isoformat() == v
    except ValueError:
        ok = False
    if not ok:
        raise ValueError("must be a date such as 2024-03-02")
    return v


Id = Annotated[str, Field(min_length=1, max_length=64)]
Text = Annotated[str, Field(max_length=10_000)]
TimeOfDay = Annotated[str, AfterValidator(time_of_day)]
Number = Annotated[float, Field(allow_inf_nan=False, ge=-MAX_NUMBER, le=MAX_NUMBER)]


def odd_value(v: Any, depth: int = 0) -> str | None:
    """What is wrong with a free-form JSON value, or None. Used where no model describes the input."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int | float):
        return None if math.isfinite(v) and abs(v) <= MAX_NUMBER else "a number is out of range"
    if isinstance(v, str):
        if len(v) > 10_000:
            return "a text is too long"
        return "a text has characters that cannot be stored" if "\x00" in v or _lone_surrogate(v) else None
    if depth > 4 or len(v) > 200:
        return "the input is nested too deeply or has too many parts"
    parts = [*v.keys(), *v.values()] if isinstance(v, dict) else v
    return next((w for x in parts if (w := odd_value(x, depth + 1))), None)


def _lone_surrogate(v: str) -> bool:
    return any("\ud800" <= ch <= "\udfff" for ch in v)


def plain(e: ValidationError | RequestValidationError) -> str:
    """The first problem of a failed validation as one sentence, without repeating the input."""
    first = e.errors()[0]
    if first["type"] in ("json_invalid", "model_attributes_type"):
        return "the request body is not a JSON object"
    where = ".".join(str(x) for x in first["loc"] if x not in ("body", "query", "path")) or "the request"
    what = str(first["msg"]).removeprefix("Value error, ")
    return f"{where[:60]}: {what[0].lower() + what[1:]}"[:180]


# ---------------------------------------------------------------- answers

def _answer(status: int, detail: str, retry_s: int | None = None) -> JSONResponse:
    return JSONResponse({"detail": detail}, status, {"Retry-After": str(retry_s)} if retry_s else None)


class RetryRoute(APIRoute):
    """Reads are tried once more when the database was busy or the connection had been dropped."""

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()

        async def run(request: Request) -> Response:
            try:
                return await handler(request)
            except BUSY as e:
                if request.method != "GET":
                    raise
                log.warning("database: %s; trying %s again", _short(e), request.url.path)
                await asyncio.sleep(0.2)
                return await handler(request)

        return run


def _short(e: BaseException) -> str:
    return f"{type(e).__name__}: {str(e).splitlines()[0][:160]}" if str(e) else type(e).__name__


def install(app: FastAPI) -> None:
    async def invalid(_: Request, e: Exception) -> Response:
        assert isinstance(e, RequestValidationError)
        return _answer(422, plain(e))

    async def busy(request: Request, e: Exception) -> Response:
        log.warning("%s %s answered 503: %s", request.method, request.url.path, _short(e))
        return _answer(503, str(e) if isinstance(e, Busy) else "the database is busy; please try again in a moment", 2)

    async def conflict(_: Request, e: Exception) -> Response:
        return _answer(409, "somebody else changed this at the same moment; please try again")

    async def unstorable(_: Request, e: Exception) -> Response:
        return _answer(400, "a value is too long or not of the right kind")

    async def unexpected(request: Request, e: Exception) -> Response:
        log.error("%s %s failed", request.method, request.url.path, exc_info=e)
        return _answer(500, "something went wrong on our side; it has been logged")

    app.add_exception_handler(RequestValidationError, invalid)
    app.add_exception_handler(Busy, busy)
    for t in BUSY:
        app.add_exception_handler(t, busy)
    app.add_exception_handler(sa.IntegrityError, conflict)
    app.add_exception_handler(sa.DataError, unstorable)
    app.add_exception_handler(Exception, unexpected)


class BodyGuard:
    """Refuses oversized bodies before they fill the memory, and null characters, which Postgres cannot store."""

    def __init__(self, app: Any, limit: int = MAX_BODY) -> None:
        self.app, self.limit = app, limit

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if "\x00" in scope.get("path", "") or b"%00" in scope.get("query_string", b""):
            return await _answer(400, "the address has characters that are not allowed")(scope, receive, send)
        size = next((v for k, v in scope.get("headers", []) if k == b"content-length"), b"0")
        if not size.isdigit() or int(size[:20]) > self.limit:
            return await _answer(413, "the request is too large")(scope, receive, send)
        if scope["method"] not in ("POST", "PUT", "PATCH", "DELETE"):
            return await self.app(scope, receive, send)
        body = bytearray()
        more = True
        while more:
            m = await receive()
            if m["type"] == "http.disconnect":
                return None
            body += m.get("body", b"")
            more = m.get("more_body", False)
            if len(body) > self.limit:
                return await _answer(413, "the request is too large")(scope, receive, send)
        if b"\x00" in body or b"\\u0000" in body:
            return await _answer(400, "the request has characters that are not allowed")(scope, receive, send)
        sent = False

        async def again() -> dict:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        return await self.app(scope, again, send)


def trim(d: dict, keep: int) -> None:
    """Drop the oldest entries of an insertion-ordered dict that would otherwise grow for ever."""
    while len(d) > keep:
        d.pop(next(iter(d)), None)


def allow_many_files() -> None:
    """Use all the open files the system allows: each open village and each open screen needs a few."""
    try:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if soft != hard:
            resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))
    except (ImportError, ValueError, OSError) as e:
        log.warning("open-file limit left as it is: %s", e)
