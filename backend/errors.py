"""Shared API exception hierarchy.

Raise these from service layer; routes catch and convert to JSON responses.
Never pass raw DB errors, stack traces, or connection strings to these messages.
"""


class APIError(Exception):
    """Base class for all application-level errors."""
    status_code: int = 500

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ValidationError(APIError):
    """400 — missing or malformed request field."""
    status_code = 400


class NotFoundError(APIError):
    """404 — requested resource does not exist."""
    status_code = 404


class ConflictError(APIError):
    """409 — state conflict (e.g. wallet is locked)."""
    status_code = 409


class UnprocessableError(APIError):
    """422 — request is well-formed but business rule rejected it."""
    status_code = 422
