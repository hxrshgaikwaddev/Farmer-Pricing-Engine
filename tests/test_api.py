"""Unit and integration tests for pricing_engine.api."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from flask.testing import FlaskClient
import pytest

from pricing_engine.api import create_app
from pricing_engine.api.serializers import money_field
from pricing_engine.exceptions import ConfigFileError

FIXED_NOW = datetime(2026, 12, 18, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
SAMPLE_CONFIG_PATH = Path("data/sample_config.json")


def _assert_no_floats(obj: Any) -> None:
    """Recursively assert that parsed JSON contains no float values."""
    if isinstance(obj, float):
        raise AssertionError(f"Unexpected float in JSON response: {obj!r}")
    if isinstance(obj, dict):
        for value in obj.values():
            _assert_no_floats(value)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_floats(item)
    else:
        assert obj is None or isinstance(obj, (str, int, bool))


@pytest.fixture
def client() -> FlaskClient:
    """Return a Flask test client wired with sample_config and FIXED_NOW."""
    app = create_app(SAMPLE_CONFIG_PATH, clock=lambda: FIXED_NOW)
    return app.test_client()


def test_health_endpoint(client: FlaskClient) -> None:
    """GET /health returns 200 {"status": "ok"}."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_products_endpoint(client: FlaskClient) -> None:
    """GET /products returns 8 products with INR formatting and GST rates."""
    resp = client.get("/products")
    assert resp.status_code == 200
    data = resp.get_json()
    _assert_no_floats(data)

    assert len(data["products"]) == 8
    first = data["products"][0]
    assert first["id"] == "SEED-WHEAT"
    assert first["unit_price"]["display"] == "₹2,200.00"
    assert first["gst_rate_percent"] == "5"


def test_coupons_endpoint(client: FlaskClient) -> None:
    """GET /coupons returns 3 coupons with DD/MM/YYYY expiry and IST status."""
    resp = client.get("/coupons")
    assert resp.status_code == 200
    data = resp.get_json()
    _assert_no_floats(data)

    by_code = {c["code"]: c for c in data["coupons"]}
    assert len(by_code) == 3
    assert by_code["OLD2025"]["expiry_date"] == "31/12/2025"
    assert by_code["OLD2025"]["expired"] is True
    assert by_code["RABI2026"]["expiry_date"] == "31/12/2026"
    assert by_code["RABI2026"]["expired"] is False


def test_price_worked_example_and_literal_rupee_symbol(client: FlaskClient) -> None:
    """POST /price worked example returns exact totals and unescaped Rupee symbol."""
    resp = client.post(
        "/price",
        json={
            "items": [
                {"product_id": "SEED-WHEAT", "quantity": 10},
                {"product_id": "MACH-TRACTOR", "quantity": 1},
            ],
            "coupon_code": "RABI2026",
        },
    )
    assert resp.status_code == 200
    raw_text = resp.get_data(as_text=True)
    assert "₹" in raw_text
    assert "\\u20b9" not in raw_text

    data = resp.get_json()
    _assert_no_floats(data)
    assert data["invoice_date"] == "18/12/2026"
    assert data["totals"]["grand_total"]["value"] == "687366.45"
    assert data["totals"]["grand_total"]["display"] == "₹6,87,366.45"


def test_price_coupon_omitted_null_and_lowercase(client: FlaskClient) -> None:
    """Omitted or null coupon returns null; lowercase coupon normalises."""
    r_omit = client.post("/price", json={"items": [{"product_id": "FERT-UREA", "quantity": 3}]})
    assert r_omit.status_code == 200
    assert r_omit.get_json()["coupon_code"] is None

    r_null = client.post(
        "/price",
        json={"items": [{"product_id": "FERT-UREA", "quantity": 3}], "coupon_code": None},
    )
    assert r_null.status_code == 200
    assert r_null.get_json()["coupon_code"] is None

    r_lower = client.post(
        "/price",
        json={"items": [{"product_id": "SEED-WHEAT", "quantity": 10}], "coupon_code": "rabi2026"},
    )
    assert r_lower.status_code == 200
    assert r_lower.get_json()["coupon_code"] == "RABI2026"


@pytest.mark.parametrize(
    ("kwargs", "expected_type"),
    [
        ({"data": "{bad", "content_type": "application/json"}, "BadRequestError"),
        ({"json": [1, 2]}, "BadRequestError"),
        ({"json": {"coupon_code": "RABI2026"}}, "BadRequestError"),
        ({"json": {"items": []}}, "BadRequestError"),
        ({"json": {"items": [{"product_id": "SEED-WHEAT", "quantity": 1}], "coupon": "X"}}, "BadRequestError"),
        ({"json": {"items": [{"product_id": "SEED-WHEAT", "quantity": 1, "extra": 1}]}}, "BadRequestError"),
        ({"json": {"items": [{"quantity": 1}]}}, "BadRequestError"),
        ({"json": {"items": [{"product_id": 123, "quantity": 1}]}}, "InvalidCartError"),
        ({"json": {"items": [{"product_id": "SEED-WHEAT", "quantity": 1}], "coupon_code": 123}}, "BadRequestError"),
        ({"data": "items=1", "content_type": "text/plain"}, "BadRequestError"),
    ],
)
def test_price_bad_requests_return_400(
    client: FlaskClient,
    kwargs: dict[str, Any],
    expected_type: str,
) -> None:
    """Malformed POST /price payloads return 400 with structured error.type."""
    resp = client.post("/price", **kwargs)
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["error"]["type"] == expected_type
    assert data["error"]["message"]


@pytest.mark.parametrize("bad_qty", [0, -1, 2.5, "3", True])
def test_price_invalid_quantities_return_400(
    client: FlaskClient,
    bad_qty: object,
) -> None:
    """Invalid item quantities return 400 InvalidCartError."""
    resp = client.post(
        "/price",
        json={"items": [{"product_id": "SEED-WHEAT", "quantity": bad_qty}]},
    )
    assert resp.status_code == 400
    assert resp.get_json()["error"]["type"] == "InvalidCartError"


def test_price_unprocessable_422_errors(client: FlaskClient) -> None:
    """Unknown product, unknown coupon, expired coupon, and minimum not met return 422."""
    r_prod = client.post("/price", json={"items": [{"product_id": "NO-SUCH", "quantity": 1}]})
    assert r_prod.status_code == 422
    assert r_prod.get_json()["error"]["type"] == "UnknownProductError"

    r_unknown_cp = client.post(
        "/price",
        json={"items": [{"product_id": "SEED-WHEAT", "quantity": 10}], "coupon_code": "NOPE"},
    )
    assert r_unknown_cp.status_code == 422
    assert r_unknown_cp.get_json()["error"]["type"] == "CouponNotFoundError"

    r_exp = client.post(
        "/price",
        json={"items": [{"product_id": "SEED-WHEAT", "quantity": 10}], "coupon_code": "OLD2025"},
    )
    assert r_exp.status_code == 422
    assert "31/12/2025" in r_exp.get_json()["error"]["message"]

    r_min = client.post(
        "/price",
        json={"items": [{"product_id": "FERT-UREA", "quantity": 1}], "coupon_code": "RABI2026"},
    )
    assert r_min.status_code == 422
    assert "₹" in r_min.get_json()["error"]["message"]


def test_404_and_405_json_error_shape(client: FlaskClient) -> None:
    """Unknown routes (404) and wrong methods (405) return standard JSON error."""
    r404 = client.get("/nothing")
    assert r404.status_code == 404
    assert r404.get_json()["error"]["type"] == "NotFound"

    r405 = client.get("/price")
    assert r405.status_code == 405
    assert r405.get_json()["error"]["type"] == "MethodNotAllowed"


def test_unexpected_clock_error_returns_500_without_leaking_details() -> None:
    """Unhandled exceptions return 500 with generic message."""
    def broken_clock() -> datetime:
        raise RuntimeError("boom")

    app = create_app(SAMPLE_CONFIG_PATH, clock=broken_clock)
    client = app.test_client()

    resp = client.post(
        "/price",
        json={"items": [{"product_id": "SEED-WHEAT", "quantity": 1}]},
    )
    assert resp.status_code == 500
    data = resp.get_json()
    assert data["error"]["message"] == "Unexpected server error"
    assert "boom" not in resp.get_data(as_text=True)


def test_create_app_missing_config_and_env_var(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """create_app fails fast on missing config and respects PRICING_CONFIG_PATH."""
    with pytest.raises(ConfigFileError):
        create_app(tmp_path / "missing.json")

    monkeypatch.setenv("PRICING_CONFIG_PATH", str(SAMPLE_CONFIG_PATH.resolve()))
    app = create_app(clock=lambda: FIXED_NOW)
    assert app.test_client().get("/health").status_code == 200


def test_serializer_money_field() -> None:
    """money_field formats value, display, and short lakh/crore strings."""
    assert money_field(Decimal("1234567.5")) == {
        "value": "1234567.50",
        "display": "₹12,34,567.50",
        "short": "₹12.35 lakh",
    }
