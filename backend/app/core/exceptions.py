"""Application exception types."""


class AppError(Exception):
    """Base class for all application-level errors."""


class AuthenticationError(AppError):
    """Raised when credentials or session tokens are invalid, expired, or revoked."""


class AuthorizationError(AppError):
    """Raised when an authenticated user lacks permission for a resource or action."""


class ConflictError(AppError):
    """Raised on uniqueness or state conflicts (e.g., duplicate email or slug)."""


class NotFoundError(AppError):
    """Raised when a requested resource does not exist (or is inaccessible)."""


class DomainValidationError(AppError):
    """Raised when business/domain validation fails."""


class RateLimitError(AppError):
    """Raised when a rate limit is exceeded."""

    def __init__(self, message: str = "Too many requests", retry_after: int = 60) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class EncryptionError(AppError):
    """Raised when encryption, decryption, or key configuration fails."""


class ServiceUnavailableError(AppError):
    """Raised when a required security/infrastructure dependency (e.g. Redis) is unavailable."""
