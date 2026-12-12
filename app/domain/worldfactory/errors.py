"""Error envelope `{code, message, details, request_id}` (docs/06-data-and-api.md).

The chassis owns the FastAPI app (no app-level exception handler from the
domain), so the envelope is produced by a custom APIRoute class used by the
World Factory router only.
"""

import logging
import uuid
from typing import Any, Callable

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("worldfactory")


class WFError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def not_found(what: str = "resource") -> WFError:
    # Same answer whether the resource does not exist or belongs to another
    # tenant: never reveal existence.
    return WFError(404, "not_found", f"{what} not found")


def conflict(code: str, message: str, details: Any = None) -> WFError:
    return WFError(409, code, message, details)


def unprocessable(code: str, message: str, details: Any = None) -> WFError:
    return WFError(422, code, message, details)


def envelope(status: int, code: str, message: str, details: Any, request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"code": code, "message": message, "details": details, "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


class WFRoute(APIRoute):
    def get_route_handler(self) -> Callable:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
            if len(request_id) > 64 or not request_id.isascii():
                request_id = uuid.uuid4().hex
            request.state.request_id = request_id
            try:
                return await original(request)
            except WFError as exc:
                return envelope(exc.status, exc.code, exc.message, exc.details, request_id)
            except RequestValidationError as exc:
                details = [
                    {"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()
                ]
                return envelope(422, "validation_error", "invalid request", details, request_id)
            except StarletteHTTPException as exc:
                code = {401: "unauthenticated", 403: "forbidden", 404: "not_found"}.get(
                    exc.status_code, "http_error"
                )
                message = exc.detail if isinstance(exc.detail, str) else code
                return envelope(exc.status_code, code, message, None, request_id)

        return handler
