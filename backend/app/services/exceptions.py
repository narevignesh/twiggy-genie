"""Domain exceptions shared across services and mapped cleanly by REST and MCP layers."""


class ServiceError(Exception):
    """Base domain error with HTTP-friendly status code."""

    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code
        self.message = message


class ConflictError(ServiceError):
    """Raised when attempting to create a duplicate resource."""

    status_code = 409


class UnauthorizedError(ServiceError):
    """Raised when authentication credentials or tokens are missing or invalid."""

    status_code = 401


class ForbiddenError(ServiceError):
    """Raised when an authenticated user attempts to access another user's resource."""

    status_code = 403


class NotFoundError(ServiceError):
    """Raised when a requested resource does not exist."""

    status_code = 404


class ValidationServiceError(ServiceError):
    """Raised when business validation rules fail."""

    status_code = 422
