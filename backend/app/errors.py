"""One consistent error shape: {"error": {"code", "message", "details"?}}."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: list | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details


def _body(code: str, message: str, details: list | None = None) -> dict:
    err = {"code": code, "message": message}
    if details:
        err["details"] = details
    return {"error": err}


UNIQUE_MESSAGES = {
    "categories_slug_uq": ("slug", "A category with this slug already exists"),
    "products_slug_uq": ("slug", "A product with this slug already exists"),
    "skus_code_uq": ("sku_code", "A SKU with this code already exists"),
    "variants_product_options_uq": ("options", "This option combination already exists for the product"),
    "users_email_uq": ("email", "This email is already registered"),
}


def _from_db_error(exc: DBAPIError) -> ApiError | None:
    orig = exc.orig
    code = getattr(orig, "pgcode", None)
    diag = getattr(orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    detail = getattr(diag, "message_detail", "") or ""
    if code == "23505":
        field, message = UNIQUE_MESSAGES.get(constraint, ("unknown", "Duplicate value"))
        return ApiError(409, "DUPLICATE", message, [{"field": field, "message": message}])
    if code == "23503":
        if "is not present in table" in detail:
            return ApiError(422, "INVALID_REFERENCE", "Referenced record does not exist")
        return ApiError(409, "IN_USE", "Record is still referenced by other records")
    if code == "23514":
        return ApiError(422, "CONSTRAINT_VIOLATION", f"Value rejected by database rule ({constraint})")
    if code == "CT001":
        return ApiError(422, "CATEGORY_CYCLE", "A category cannot be its own ancestor")
    return None


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return JSONResponse(_body(exc.code, exc.message, exc.details), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path")) or "(body)", "message": e["msg"]}
            for e in exc.errors()
        ]
        return JSONResponse(_body("VALIDATION_ERROR", "Request validation failed", details), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        codes = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 401: "UNAUTHENTICATED", 403: "FORBIDDEN"}
        return JSONResponse(
            _body(codes.get(exc.status_code, "HTTP_ERROR"), str(exc.detail)), status_code=exc.status_code
        )

    @app.exception_handler(DBAPIError)
    async def db_error(request: Request, exc: DBAPIError):
        mapped = _from_db_error(exc)
        if mapped is None:
            raise exc
        return JSONResponse(_body(mapped.code, mapped.message, mapped.details), status_code=mapped.status)
