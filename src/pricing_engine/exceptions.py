"""Custom exceptions for the Farmer Pricing Engine."""

__all__ = [
    "PricingEngineError",
    "InvalidMoneyError",
    "InvalidDateError",
    "ConfigError",
    "ConfigFileError",
    "ConfigValidationError",
    "InvalidCartError",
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
