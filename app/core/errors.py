import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

logger = logging.getLogger("stoq")


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def unauthenticated(message: str = "Sesi tidak valid. Silakan login kembali.") -> AppError:
    return AppError(401, "UNAUTHENTICATED", message)


def forbidden(message: str = "Anda tidak punya akses untuk tindakan ini.") -> AppError:
    return AppError(403, "FORBIDDEN", message)


def idempotency_key_reused() -> AppError:
    return AppError(
        409, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key sudah dipakai untuk isi yang berbeda."
    )


def not_found(message: str = "Data tidak ditemukan.") -> AppError:
    # Dipakai juga untuk data milik pihak lain, supaya keberadaannya tidak bocor.
    return AppError(404, "NOT_FOUND", message)


def error_response(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details}}
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(jsonable_encoder(body), status_code=status, headers=headers)


HTTP_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        code = HTTP_CODES.get(exc.status_code, "HTTP_ERROR")
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Nilai input sengaja tidak dikembalikan: bisa berisi password.
        details = [
            {"field": ".".join(map(str, e["loc"])), "message": e["msg"], "type": e["type"]}
            for e in exc.errors()
        ]
        return error_response(422, "VALIDATION_ERROR", "Input tidak valid.", details)

    @app.exception_handler(Exception)
    def unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Error tidak tertangani", exc_info=exc)
        return error_response(500, "INTERNAL_ERROR", "Terjadi kesalahan pada server.")
