"""JSON configuration file reader and loader."""

from decimal import Decimal
import json
from pathlib import Path
from typing import Any

from pricing_engine.config.parser import parse_config
from pricing_engine.config.validator import validate_config
from pricing_engine.exceptions import ConfigFileError
from pricing_engine.models import PricingConfig

__all__ = ["read_config_file", "load_config"]


def _reject_json_constant(constant: str) -> Any:
    """Reject non-standard JSON constants such as NaN and Infinity."""
    raise ConfigFileError(
        f"Invalid JSON constant {constant!r} is not allowed in configuration."
    )


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a dict from JSON object pairs while rejecting duplicate keys."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ConfigFileError(f"Duplicate JSON key {key!r} in configuration.")
        result[key] = value
    return result


def read_config_file(path: str | Path) -> dict[str, Any]:
    """Read and parse a UTF-8 JSON configuration file into a dictionary.

    Decimal numbers are parsed directly via ``Decimal`` without binary float
    intermediation, and duplicate JSON object keys or non-finite constants
    (``NaN``, ``Infinity``) are rejected.

    Args:
        path: Filesystem path to the JSON configuration file.

    Returns:
        Top-level JSON object as a Python dictionary.

    Raises:
        ConfigFileError: If the file is missing, unreadable, a directory,
            empty, malformed JSON, or not a top-level JSON object.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise ConfigFileError(f"Configuration file not found: {file_path}")
    if file_path.is_dir():
        raise ConfigFileError(
            f"Configuration path is a directory, expected a file: {file_path}"
        )

    try:
        text = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigFileError(
            f"Unable to read configuration file {file_path}: {exc}"
        ) from exc

    if not text.strip():
        raise ConfigFileError(f"Configuration file is empty: {file_path}")

    try:
        parsed = json.loads(
            text,
            parse_float=Decimal,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except json.JSONDecodeError as exc:
        raise ConfigFileError(
            f"Malformed JSON in {file_path} at line {exc.lineno}, "
            f"column {exc.colno}: {exc.msg}."
        ) from exc

    if not isinstance(parsed, dict):
        raise ConfigFileError(
            f"Top-level JSON value in {file_path} must be an object, "
            f"got {type(parsed).__name__}."
        )

    return parsed


def load_config(path: str | Path) -> PricingConfig:
    """Read, parse, and validate a JSON pricing configuration file.

    Args:
        path: Filesystem path to the JSON configuration file.

    Returns:
        A fully validated :class:`PricingConfig` instance.

    Raises:
        ConfigFileError: If reading or JSON parsing fails.
        ConfigValidationError: If schema, field, or cross-reference checks fail.
    """
    raw = read_config_file(path)
    config = parse_config(raw)
    validate_config(config)
    return config
