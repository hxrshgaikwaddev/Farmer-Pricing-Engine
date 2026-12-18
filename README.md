# Farmer Pricing Engine

A config-driven pricing and invoicing engine built for a farmer-producer organisation (FPO). All product catalog items, GST slabs, percentage discount rules, and promotional coupons live in a validated JSON configuration file, allowing pricing teams to launch seasonal offers or update tax rates without modifying application code.

---

## Features

- **Config-driven rules**: Products, GST slabs, discount rules, and coupons are loaded from JSON and validated at startup.
- **Exact `Decimal` arithmetic**: All monetary and percentage calculations use `decimal.Decimal` with `ROUND_HALF_UP` to the nearest paisa (`0.01`), eliminating floating-point drift and banker's rounding.
- **India-locale formatting & dates**: Full Indian digit grouping (`₹12,34,567.89`), compact lakh/crore short forms (`₹12.35 lakh`, `₹1.00 crore`), strict `DD/MM/YYYY` date parsing, and IST (`Asia/Kolkata`) coupon expiry handling.
- **Deterministic discount & tax pipeline**: Supports priority-ordered compound product discounts, exclusive rules, post-discount coupon minimums, and per-line category GST.
- **Flask JSON API**: Clean HTTP endpoints (`/health`, `/products`, `/coupons`, `/price`) with structured JSON errors and unescaped `₹` output.

---

## Tech Stack

- **Python**: 3.14 (standard library: `dataclasses`, `decimal`, `datetime`, `zoneinfo`, `json`, `pathlib`, `typing`)
- **Web framework**: Flask (`3.1.3`)
- **Testing**: pytest (`9.2.0`)
- **Timezone data**: `tzdata` (`2026.6`, required for `Asia/Kolkata` on Windows)

---

## Project Structure

```text
Farmer-Pricing-Engine/
├── data/
│   └── sample_config.json          # Sample FPO catalog, GST slabs, discount rules, and coupons
├── src/pricing_engine/
│   ├── __init__.py                 # Package version and public utility/exception exports
│   ├── exceptions.py               # Domain, config, cart, coupon, and API exception hierarchy
│   ├── money.py                    # Strict Decimal conversion and ROUND_HALF_UP paisa rounding
│   ├── formatting_in.py            # Indian currency, lakh/crore grouping, and number formatting
│   ├── dates_in.py                 # IST timezone helpers, DD/MM/YYYY parsing, and expiry checks
│   ├── models/                     # Frozen dataclasses (Product, CartLine, DiscountRule, Coupon, GSTSlab, Invoice)
│   ├── config/                     # JSON file reader, strict parser, and cross-reference validator
│   ├── engine/                     # Discount resolver, coupon/GST calculators, and price_cart pipeline
│   └── api/                        # JSON serializers and Flask application factory
├── tests/                          # 208 pytest unit and integration tests
├── DESIGN.md                       # Architecture, schema, algorithm, and API design note
├── pytest.ini                      # Pytest configuration (testpaths = tests, pythonpath = src)
├── requirements.txt                # Pinned runtime and test dependencies
└── run_api.py                      # Development server entrypoint (127.0.0.1:5000)
```

---

## Setup (Windows PowerShell)

Create and populate the virtual environment, then install dependencies using the venv interpreter explicitly:

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## Run the Tests

Run the full `pytest` suite (**208 tests**):

```powershell
.venv\Scripts\python.exe -m pytest -v
```

---

## Run the API

Start the Flask development server on `http://127.0.0.1:5000`:

```powershell
.venv\Scripts\python.exe run_api.py
```

By default, the API loads `data/sample_config.json`. To load a custom configuration file, set `PRICING_CONFIG_PATH`:

```powershell
$env:PRICING_CONFIG_PATH = "D:\path\to\custom_config.json"
.venv\Scripts\python.exe run_api.py
```

---

## Configuration

See [data/sample_config.json](data/sample_config.json) for a working example and [DESIGN.md](DESIGN.md) for the full JSON schema.

Top-level sections:
- `gst_slabs`: Maps category name to GST rate percentage (`seeds`: `5`, `fertilizer`: `5`, `small_tools`: `12`, `heavy_machinery`: `18`).
- `products`: List of `{id, name, category, unit_price}`.
- `discount_rules`: List of `{id, name, percent, categories, product_ids, priority, exclusive}`.
- `coupons`: List of `{code, percent, expiry_date ("DD/MM/YYYY"), min_order_value}`.

**Adding a new coupon or discount rule without code changes**:
1. Open `data/sample_config.json` (or your custom config file).
2. Append a new object to `"coupons"` (with a unique uppercase-normalised `code` and `DD/MM/YYYY` `expiry_date`) or `"discount_rules"` (referencing an existing category or product ID).
3. Restart the API; the loader validates all fields and cross-references at startup.

---

## Business Rules

- **Calculation order**: Product discount → Coupon → GST.
- **Compounding**: Multiple non-exclusive product discounts on a line compound (`10%` then `5%` = `price × 0.90 × 0.95`), rounded once at the end of the line.
- **Exclusivity**: If any matching rule has `exclusive: true`, only the first exclusive rule (by priority, then alphabetical `id`) applies to that line; cart-level coupons can still apply.
- **Priority**: Lower priority numbers apply first; ties are broken alphabetically by rule `id`.
- **Rounding**: `ROUND_HALF_UP` to the nearest paisa (`0.01`) per line; invoice totals are the sums of the rounded line values.
- **Coupon expiry & minimum**: Coupons are valid inclusively through `23:59:59` IST on `expiry_date`. `min_order_value` is checked against the cart subtotal **after** product discounts and **before** coupon and GST.

---

## API Reference

### Endpoints
| Method & Path | Description | Status |
| --- | --- | --- |
| `GET /health` | Health check (`{"status": "ok"}`) | `200` |
| `GET /products` | List configured products with INR display and GST rates | `200` |
| `GET /coupons` | List configured coupons with IST expiry status | `200` |
| `POST /price` | Price a cart (`items` + optional `coupon_code`) into an invoice | `200` |

### PowerShell Example (`RABI2026` Worked Example)

```powershell
$body = @{
    items = @(
        @{ product_id = "SEED-WHEAT"; quantity = 10 },
        @{ product_id = "MACH-TRACTOR"; quantity = 1 }
    )
    coupon_code = "RABI2026"
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Uri "http://127.0.0.1:5000/price" -Method Post -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 5
```

**Response excerpt**:
```json
{
  "currency": "INR",
  "coupon_code": "RABI2026",
  "totals": {
    "gross_total": { "value": "672000.00", "display": "₹6,72,000.00", "short": "₹6.72 lakh" },
    "total_discount": { "value": "22690.00", "display": "₹22,690.00", "short": "₹22,690.00" },
    "subtotal_after_discount": { "value": "649310.00", "display": "₹6,49,310.00", "short": "₹6.49 lakh" },
    "total_coupon_discount": { "value": "64931.00", "display": "₹64,931.00", "short": "₹64,931.00" },
    "taxable_total": { "value": "584379.00", "display": "₹5,84,379.00", "short": "₹5.84 lakh" },
    "total_gst": { "value": "102987.45", "display": "₹1,02,987.45", "short": "₹1.03 lakh" },
    "grand_total": { "value": "687366.45", "display": "₹6,87,366.45", "short": "₹6.87 lakh" }
  }
}
```

### Error Responses
All errors return `{"error": {"type": "<ExceptionClassName>", "message": "<text>"}}`:
- `400`: `BadRequestError`, `InvalidCartError` (malformed JSON, missing/extra keys, invalid quantities).
- `422`: `UnknownProductError`, `CouponNotFoundError`, `CouponExpiredError`, `CouponMinimumNotMetError`.
- `404` / `405`: Unknown route or unsupported HTTP method.
- `500`: Unhandled server error (`"Unexpected server error"`).

---

## Worked Example (`10 × SEED-WHEAT` + `1 × MACH-TRACTOR` + `RABI2026`)

| Line / Total | Gross | Product Discount | After Discount | Coupon (10%) | Taxable | GST | Line / Grand Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `SEED-WHEAT` × 10 | ₹22,000.00 | ₹3,190.00 (`SEASON-SEEDS`, `LOYALTY`) | ₹18,810.00 | ₹1,881.00 | ₹16,929.00 | ₹846.45 (5%) | **₹17,775.45** |
| `MACH-TRACTOR` × 1 | ₹6,50,000.00 | ₹19,500.00 (`TRACTOR-FESTIVE`) | ₹6,30,500.00 | ₹63,050.00 | ₹5,67,450.00 | ₹1,02,141.00 (18%) | **₹6,69,591.00** |
| **Invoice Totals** | **₹6,72,000.00** | **₹22,690.00** | **₹6,49,310.00** | **₹64,931.00** | **₹5,84,379.00** | **₹1,02,987.45** | **₹6,87,366.45** |

---

## Design Decisions & Limitations

- **Percentage discounts only**: Flat-amount (fixed rupee) discounts are out of scope.
- **No CGST / SGST / IGST split**: Invoices report total GST per line and across the cart.
- **Uniform customer pricing**: Customer segments or member tiers are not differentiated.
