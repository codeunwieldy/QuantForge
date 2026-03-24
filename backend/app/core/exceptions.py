"""Application-wide exception definitions."""

from typing import Any, Optional


class QuantForgeError(Exception):
    """Base exception for all QuantForge errors."""

    def __init__(self, message: str, detail: Optional[Any] = None):
        self.message = message
        self.detail = detail
        super().__init__(message)


class NotFoundError(QuantForgeError):
    """Resource not found."""
    pass


class AuthenticationError(QuantForgeError):
    """Authentication failure."""
    pass


class AuthorizationError(QuantForgeError):
    """Authorization failure - user lacks permission."""
    pass


class ValidationError(QuantForgeError):
    """Input validation failure."""
    pass


class CompilationError(QuantForgeError):
    """Strategy compilation failure."""
    pass


class EngineError(QuantForgeError):
    """Backtest engine execution failure."""
    pass


class CancellationError(QuantForgeError):
    """Backtest execution cancelled by the user."""
    pass


class DataError(QuantForgeError):
    """Data loading or processing failure."""
    pass


class ExplanationError(QuantForgeError):
    """AI explanation generation failure."""
    pass


class StorageError(QuantForgeError):
    """File storage failure."""
    pass


class RateLimitError(QuantForgeError):
    """Rate limit exceeded."""
    pass
