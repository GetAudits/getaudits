"""One error shape for every service: {"error": {code, message, details, requestId}}."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from getaudits_shared.ids import new_id


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def _request_id(request: Request) -> str:
    existing = getattr(request.state, "request_id", None)
    if existing:
        return existing
    rid = request.headers.get("x-request-id") or new_id()
    request.state.request_id = rid
    return rid


def error_body(code: str, message: str, details: Any, request_id: str) -> dict[str, Any]:
    return {
        "error": {"code": code, "message": message, "details": details, "requestId": request_id}
    }


def _respond(status: int, code: str, message: str, details: Any, request: Request) -> JSONResponse:
    rid = _request_id(request)
    return JSONResponse(
        status_code=status,
        content=error_body(code, message, details, rid),
        headers={"x-request-id": rid},
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return _respond(exc.status, exc.code, exc.message, exc.details, request)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else f"http_{exc.status_code}"
        return _respond(exc.status_code, code, str(exc.detail), None, request)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"loc": [str(p) for p in e["loc"]], "message": e["msg"], "type": e["type"]}
            for e in exc.errors()
        ]
        return _respond(422, "validation_error", "Request validation failed", details, request)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        return _respond(500, "internal_error", "Internal server error", None, request)
