"""Unit tests for pricing_engine.config.loader."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pricing_engine.config import load_config, read_config_file
from pricing_engine.exceptions import (
    ConfigError,
    ConfigFileError,
    ConfigValidationError,
)


def test_sample_config_loads_successfully() -> None:
    """data/sample_config.json loads with expected counts, GST rates, and coupon."""
    cfg = load_config(Path("data/sample_config.json"))

    assert len(cfg.products) == 8
    assert len(cfg.discount_rules) == 5
    assert len(cfg.coupons) == 3

    assert cfg.gst_slabs["seeds"].rate_percent == Decimal("5")
    assert cfg.gst_slabs["fertilizer"].rate_percent == Decimal("5")
    assert cfg.gst_slabs["small_tools"].rate_percent == Decimal("12")
    assert cfg.gst_slabs["heavy_machinery"].rate_percent == Decimal("18")

    assert cfg.products["SEED-PADDY"].unit_price == Decimal("650.50")
    assert isinstance(cfg.products["SEED-PADDY"].unit_price, Decimal)

    rabi = cfg.coupons["RABI2026"]
    assert rabi.expiry_date == date(2026, 12, 31)
    assert rabi.min_order_value == Decimal("10000")


def test_read_config_file_missing_and_directory(tmp_path: Path) -> None:
    """read_config_file raises ConfigFileError for missing files and directories."""
    with pytest.raises(ConfigFileError):
        read_config_file(tmp_path / "does_not_exist.json")

    with pytest.raises(ConfigFileError):
        read_config_file(tmp_path)


def test_read_config_file_empty_and_top_level_list(tmp_path: Path) -> None:
    """read_config_file rejects empty files and non-object top-level JSON."""
    empty_file = tmp_path / "empty.json"
    empty_file.write_text("   \n", encoding="utf-8")
    with pytest.raises(ConfigFileError):
        read_config_file(empty_file)

    list_file = tmp_path / "list.json"
    list_file.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(ConfigFileError):
        read_config_file(list_file)


def test_read_config_file_malformed_json_reports_line_and_column(
    tmp_path: Path,
) -> None:
    """read_config_file includes line and column numbers for malformed JSON."""
    bad_file = tmp_path / "bad.json"
    bad_file.write_text('{\n  "gst_slabs": }\n', encoding="utf-8")

    with pytest.raises(ConfigFileError, match=r"line 2, column"):
        read_config_file(bad_file)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_read_config_file_rejects_json_constants(
    tmp_path: Path,
    constant: str,
) -> None:
    """read_config_file rejects NaN, Infinity, and -Infinity."""
    bad_file = tmp_path / "const.json"
    bad_file.write_text(f'{{"gst_slabs": {{"seeds": {constant}}}}}', encoding="utf-8")

    with pytest.raises(ConfigFileError):
        read_config_file(bad_file)


def test_read_config_file_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    """read_config_file rejects duplicate keys in any JSON object."""
    dup_file = tmp_path / "dup.json"
    dup_file.write_text(
        '{"gst_slabs": {"seeds": 5, "seeds": 12}}',
        encoding="utf-8",
    )

    with pytest.raises(ConfigFileError, match="Duplicate JSON key"):
        read_config_file(dup_file)


def test_config_errors_inherit_from_config_error() -> None:
    """ConfigFileError and ConfigValidationError are subclasses of ConfigError."""
    assert issubclass(ConfigFileError, ConfigError)
    assert issubclass(ConfigValidationError, ConfigError)
