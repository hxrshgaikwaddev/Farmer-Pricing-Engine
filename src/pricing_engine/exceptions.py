"""Custom exceptions for the Farmer Pricing Engine."""

__all__ = [
    "PricingEngineError",
    "InvalidMoneyError",
    "InvalidDateError",
    "ConfigError",
    "ConfigFileError",
    "ConfigValidationError",
    "InvalidCartError",
    "UnknownProductError",
    "BadRequestError",
    "CouponError",
    "CouponNotFoundError",
    "CouponExpiredError",
    "CouponMinimumNotMetError",
]


class PricingEngineError(Exception):
    """Base exception for all pricing engine errors."""


class InvalidMoneyError(PricingEngineError):
    """Raised when a monetary or numeric input is invalid or unsupported."""


class InvalidDateError(PricingEngineError):
    """Raised when a date or timezone-aware datetime input is invalid."""


class ConfigError(PricingEngineError):
    """Base exception for all configuration problems."""


class ConfigFileError(ConfigError):
    """Raised when a configuration file is missing, unreadable, or invalid JSON."""


class ConfigValidationError(ConfigError):
    """Raised when configuration content fails schema or value validation."""


class InvalidCartError(PricingEngineError):
    """Raised when cart data is invalid."""


class UnknownProductError(InvalidCartError):
    """Raised when a cart line references a product ID not in the configuration."""


class BadRequestError(PricingEngineError):
    """Raised when an API request payload is malformed."""


class CouponError(PricingEngineError):
    """Base exception for coupon validation and application errors."""


class CouponNotFoundError(CouponError):
    """Raised when a requested coupon code does not exist in configuration."""


class CouponExpiredError(CouponError):
    """Raised when a coupon is past its expiry date in IST."""


class CouponMinimumNotMetError(CouponError):
    """Raised when the post-discount subtotal is below the coupon minimum."""
