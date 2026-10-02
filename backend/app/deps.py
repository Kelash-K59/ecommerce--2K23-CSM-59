import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import ApiError
from app.security import decode_token

bearer = HTTPBearer(auto_error=False)


def require_admin(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    """401 = no/invalid token, 403 = valid token but not an administrator."""
    if creds is None:
        raise ApiError(401, "UNAUTHENTICATED", "Missing or malformed bearer token")
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired token")
    if payload.get("role") != "admin":
        raise ApiError(403, "FORBIDDEN", "Administrator role required")
    return payload
