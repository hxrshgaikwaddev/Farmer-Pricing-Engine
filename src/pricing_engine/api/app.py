"""Flask HTTP API application factory and request handlers."""

from collections.abc import Callable
from datetime import datetime
import os
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import HTTPException

from pricing_engine.api.serializers import (
    coupon_to_dict,
    invoice_to_dict,
    product_to_dict,
)
from pricing_engine.config import load_config
from pricing_engine.dates_in import format_date_in, is_expired, now_ist
from pricing_engine.engine import gst_rate_for, price_cart
from pricing_engine.exceptions import (
    BadRequestError,
    CouponError,
    InvalidCartError,
    InvalidDateError,
    PricingEngineError,
    UnknownProductError,
)
from pricing_engine.models import CartLine, PricingConfig

__all__ = ["create_app", "parse_price_request"]

_ALLOWED_REQUEST_KEYS = frozenset({"items", "coupon_code"})
_ITEM_KEYS = frozenset({"product_id", "quantity"})


def _default_config_path() -> Path:
    """Return the default sample_config.json path relative to the project root."""
    project_root = Path(__file__).resolve().parents[3]
    return project_root / "data" / "sample_config.json"


def _resolve_config_path(config_path: str | Path | None) -> Path:
    """Resolve the configuration path from argument, env var, or default."""
    if config_path is not None:
        return Path(config_path)
    env_path = os.environ.get("PRICING_CONFIG_PATH")
    if env_path:
        return Path(env_path)
    return _default_config_path()


def _current_time(clock: Callable[[], datetime]) -> datetime:
    """Invoke clock and verify it returns a timezone-aware datetime."""
    current = clock()
    if (
        not isinstance(current, datetime)
        or current.tzinfo is None
        or current.utcoffset() is None
    ):
        raise InvalidDateError("Configured clock must return a timezone-aware datetime.")
    return current


def parse_price_request(payload: Any) -> tuple[tuple[CartLine, ...], str | None]:
    """Validate and parse a ``POST /price`` JSON request payload.

    Args:
        payload: Parsed JSON request body.

    Returns:
        A tuple ``(cart_lines, coupon_code)``.

    Raises:
        BadRequestError: If the payload structure, keys, or types are invalid.
        InvalidCartError: If any item fails ``CartLine`` validation.
    """
    if not isinstance(payload, dict):
        raise BadRequestError("Request body must be a JSON object.")

    unknown_keys = sorted(payload.keys() - _ALLOWED_REQUEST_KEYS)
    if unknown_keys:
        raise BadRequestError(f"Unknown request field: {unknown_keys[0]!r}.")

    if "items" not in payload:
        raise BadRequestError("Missing required field: 'items'.")

    raw_items = payload["items"]
    if not isinstance(raw_items, list) or not raw_items:
        raise BadRequestError("Field 'items' must be a non-empty list.")

    lines: list[CartLine] = []
    for index, raw_item in enumerate(raw_items):
        if not isinstance(raw_item, dict):
            raise BadRequestError(f"Item #{index + 1} must be a JSON object.")
        if raw_item.keys() != _ITEM_KEYS:
            raise BadRequestError(
                f"Item #{index + 1} must contain exactly 'product_id' and 'quantity'."
            )
        lines.append(
            CartLine(
                product_id=raw_item["product_id"],
                quantity=raw_item["quantity"],
            )
        )

    coupon_code = payload.get("coupon_code")
    if coupon_code is not None and not isinstance(coupon_code, str):
        raise BadRequestError("Field 'coupon_code' must be a string or null.")

    return (tuple(lines), coupon_code)


def _error_response(exc_type: str, message: str, status: int) -> tuple[Response, int]:
    """Build a standardized JSON error response."""
    return jsonify({"error": {"type": exc_type, "message": message}}), status


def create_app(
    config_path: str | Path | None = None,
    *,
    clock: Callable[[], datetime] | None = None,
) -> Flask:
    """Create and configure the Flask pricing engine application.

    Args:
        config_path: Optional path to a JSON pricing config file. Falls back to
            ``PRICING_CONFIG_PATH`` env var, then ``data/sample_config.json``.
        clock: Optional callable returning a timezone-aware ``datetime``;
            defaults to :func:`now_ist`.

    Returns:
        Configured :class:`Flask` application instance.
    """
    resolved_path = _resolve_config_path(config_path)
    pricing_config: PricingConfig = load_config(resolved_path)
    effective_clock: Callable[[], datetime] = clock if clock is not None else now_ist

    app = Flask(__name__)
    app.config["PRICING_CONFIG"] = pricing_config
    app.config["CLOCK"] = effective_clock
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    @app.get("/health")
    def health() -> tuple[Response, int]:
        return jsonify({"status": "ok"}), 200

    @app.get("/products")
    def list_products() -> tuple[Response, int]:
        cfg: PricingConfig = app.config["PRICING_CONFIG"]
        products = [
            product_to_dict(product, gst_rate_for(product.category, cfg.gst_slabs))
            for product in cfg.products.values()
        ]
        return jsonify({"products": products}), 200

    @app.get("/coupons")
    def list_coupons() -> tuple[Response, int]:
        cfg: PricingConfig = app.config["PRICING_CONFIG"]
        current_now = _current_time(app.config["CLOCK"])
        coupons = [
            coupon_to_dict(
                coupon,
                expired=is_expired(coupon.expiry_date, now=current_now),
            )
            for coupon in cfg.coupons.values()
        ]
        return jsonify({"coupons": coupons}), 200

    @app.post("/price")
    def price() -> tuple[Response, int]:
        cfg: PricingConfig = app.config["PRICING_CONFIG"]
        current_now = _current_time(app.config["CLOCK"])
        payload = request.get_json(silent=True)
        lines, coupon_code = parse_price_request(payload)
        invoice = price_cart(lines, cfg, coupon_code=coupon_code, now=current_now)
        return jsonify(
            invoice_to_dict(invoice, invoice_date=format_date_in(current_now))
        ), 200

    @app.errorhandler(PricingEngineError)
    def handle_pricing_error(exc: PricingEngineError) -> tuple[Response, int]:
        if isinstance(exc, (UnknownProductError, CouponError)):
            status = 422
        elif isinstance(exc, (BadRequestError, InvalidCartError)):
            status = 400
        else:
            status = 400
        return _error_response(type(exc).__name__, str(exc), status)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException) -> tuple[Response, int]:
        return _error_response(
            type(exc).__name__,
            exc.description or str(exc),
            exc.code or 500,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception) -> tuple[Response, int]:
        app.logger.exception("Unhandled error in pricing API")
        return _error_response(type(exc).__name__, "Unexpected server error", 500)

    return app
