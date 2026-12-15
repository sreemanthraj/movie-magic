"""Domain exceptions for Movie Magic storage and booking operations."""


class MovieMagicError(Exception):
    """Base application exception."""


class ConflictError(MovieMagicError):
    """Raised when a resource conflicts (duplicate email or seat already booked)."""


class NotFoundError(MovieMagicError):
    """Raised when a requested movie, show, user, or booking is not found."""


class ValidationError(MovieMagicError):
    """Raised when input data fails validation."""
