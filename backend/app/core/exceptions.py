"""Domain exceptions. Translated to HTTP responses by a single handler in main.py."""


class AppException(Exception):
    status_code: int = 400
    detail: str = "Application error"


class NotFoundException(AppException):
    status_code = 404
    detail = "Resource not found"


class ConflictException(AppException):
    status_code = 409
    detail = "Conflict"


class ForbiddenException(AppException):
    status_code = 403
    detail = "Forbidden"


class InsufficientFundsException(AppException):
    status_code = 402
    detail = "Insufficient funds"


class DomainValidationException(AppException):
    status_code = 422
    detail = "Validation failed"
