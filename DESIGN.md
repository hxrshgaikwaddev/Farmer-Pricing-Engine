# Farmer Pricing Engine — Design Note

## 1. Overview

The **Farmer Pricing Engine** is a config-driven pricing engine for a farmer-producer organisation (FPO). All product discount rules, promotional coupons, and GST slabs are defined in an external JSON configuration file rather than hard-coded in application logic. As a result, pricing teams can introduce new seasonal discounts, update coupon campaigns, or adjust tax slabs without modifying or redeploying source code.

---

## 2. Final Decisions

| Topic | Decision |
| --- | --- |
| Config format | JSON |
| Interface (later) | Flask API |
| Tests | `pytest` |
| Discount type | Percentage only |
| Calculation order | Product discount, then coupon, then GST |
| Stacked product discounts | Compound (`10%` then `5%` means `price × 0.90 × 0.95`, not `15%`) |
| Exclusive rule | If an exclusive rule applies to a line, no other product discount applies to that line; the coupon can still apply |
| Rule priority | Lower priority number is applied first; ties are broken by rule `id` (alphabetical) so results are deterministic |
| GST slabs | `seeds`: 5%, `fertilizer`: 5%, `small_tools` (small tools and implements): 12%, `heavy_machinery` (tractors etc.): 18%; the rate comes from the product category in the config |
| Coupons | Have a `code`, `percent`, `expiry_date`, and `min_order_value` |
| Coupon expiry | Valid through the whole expiry date, inclusive, until 11:59 PM IST (`23:59:59` IST) |
| Coupon minimum order value | Checked against the cart subtotal after product discounts and before the coupon and GST |
| Coupon allocation | Coupon percentage is applied to each line's discounted amount, so GST can be computed per line category |
| Rounding | Round half up to the nearest paisa (`ROUND_HALF_UP`), applied to each line's discount, coupon, and GST amounts; invoice totals are the sums of the rounded line values |
| Customer types | Not in scope (everyone is treated the same) |
| CGST/SGST/IGST split | Out of scope for now (show total GST only) |
| Locale | Rupee symbol (`₹`), IST time zone (`Asia/Kolkata`), `DD/MM/YYYY` dates, Indian lakh/crore digit grouping |

---

## 3. Data Model

All monetary fields use `Decimal` (never `float`).

### 3.1 `Product`
| Field | Type | Description & Validation |
| --- | --- | --- |
| `sku` | `str` | Non-empty unique product identifier |
| `name` | `str` | Non-empty display name |
| `category` | `str` | Non-empty category key; must exist in configured GST slabs |
| `unit_price` | `Decimal` | Non-negative (`>= 0`) price per unit in INR |

### 3.2 `CartLine`
| Field | Type | Description & Validation |
| --- | --- | --- |
| `product` | `Product` | Product being purchased |
| `quantity` | `int` | Positive integer (`> 0`; `bool` rejected) |

### 3.3 `DiscountRule`
| Field | Type | Description & Validation |
| --- | --- | --- |
| `id` | `str` | Non-empty unique rule identifier |
| `name` | `str` | Non-empty human-readable rule name |
| `percent` | `Decimal` | Percentage discount (`0 < percent <= 100`) |
| `applies_to_categories` | `tuple[str, ...]` / `list[str]` | Category keys this rule targets (may be empty if targeting products) |
| `applies_to_products` | `tuple[str, ...]` / `list[str]` | Product SKUs this rule targets (may be empty if targeting categories) |
| `priority` | `int` | Application order; lower number runs first (ties broken alphabetically by `id`) |
| `exclusive` | `bool` | If `True`, prevents any subsequent product discount rules from applying to the same line |

### 3.4 `Coupon`
| Field | Type | Description & Validation |
| --- | --- | --- |
| `code` | `str` | Non-empty unique coupon code |
| `percent` | `Decimal` | Percentage discount (`0 < percent <= 100`) |
| `expiry_date` | `date` | Last valid calendar date (inclusive through `23:59:59` IST) |
| `min_order_value` | `Decimal` | Non-negative (`>= 0`) minimum post-product-discount cart subtotal required |

### 3.5 `GSTSlab`
| Field | Type | Description & Validation |
| --- | --- | --- |
| `category` | `str` | Non-empty unique product category key |
| `rate` | `Decimal` | Tax rate percentage (`0 <= rate <= 100`) |

### 3.6 `LineResult` & `Invoice`
**`LineResult`** captures all per-line amounts (rounded to 2 decimal places / nearest paisa):
- `sku`, `name`, `category`, `quantity`, `unit_price`
- `base_amount`: `unit_price × quantity`
- `applied_rule_ids`: ordered list/tuple of applied discount rule IDs
- `product_discount`: rounded product discount amount
- `after_product_discount`: `base_amount - product_discount`
- `coupon_discount`: rounded coupon discount amount
- `taxable_amount`: `after_product_discount - coupon_discount`
- `gst_rate`: GST percentage from the product's category
- `gst_amount`: rounded GST amount
- `line_total`: `taxable_amount + gst_amount`

**`Invoice`** aggregates the rounded line values across the cart:
- `lines`: list/tuple of `LineResult`
- `coupon_code`: applied coupon code or `None`
- `base_subtotal`: sum of `line.base_amount`
- `total_product_discount`: sum of `line.product_discount`
- `subtotal_after_discounts`: sum of `line.after_product_discount`
- `total_coupon_discount`: sum of `line.coupon_discount`
- `taxable_total`: sum of `line.taxable_amount`
- `total_gst`: sum of `line.gst_amount`
- `grand_total`: sum of `line.line_total`

### 3.7 Global Validation Rules
- `percent` on discount rules and coupons must be `> 0` and `<= 100`.
- `quantity` on cart lines must be a positive integer (`> 0`).
- `unit_price` and `min_order_value` must be non-negative `Decimal` values (`>= 0`).
- Every product `category` must have a matching GST rate in the configuration.
- Rule `id`s and coupon `code`s must be unique within the config.
- Numeric values in JSON config must be parsed into `Decimal` without `float` intermediation (reject raw floats or parse via string/JSON `parse_float=Decimal`).

---

## 4. Key Algorithm

### 4.1 Step-by-Step Pipeline
1. **Validate cart and inputs**: Ensure cart is non-empty, each line has `quantity > 0`, `unit_price >= 0`, and each product's `category` exists in `gst_slabs`.
2. **Compute line base amount**: For each line, `base_amount = unit_price × quantity`.
3. **Resolve matching product discount rules**:
   - Filter rules where `line.product.category` is in `applies_to_categories` or `line.product.sku` is in `applies_to_products`.
   - Sort matching rules by `(rule.priority, rule.id)` ascending.
4. **Apply product discounts (compound + exclusive)**:
   - Start with `running_amount = base_amount`.
   - Iterate through sorted matching rules:
     - Apply `running_amount = running_amount × (1 - rule.percent / 100)`.
     - Record `rule.id`.
     - If `rule.exclusive` is `True`, stop applying further product discount rules to this line.
   - Compute `product_discount = round_paisa(base_amount - running_amount)` and `after_product_discount = base_amount - product_discount`.
5. **Compute cart subtotal after product discounts**:
   - `subtotal_after_discounts = sum(line.after_product_discount for line in lines)`.
6. **Validate and apply coupon (if provided)**:
   - Look up coupon by code; raise an error if unknown.
   - Convert evaluation timestamp to IST (`Asia/Kolkata`) and check `current_ist_date <= coupon.expiry_date` (valid through `23:59:59` IST on `expiry_date`).
   - Check `subtotal_after_discounts >= coupon.min_order_value`.
   - For each line, compute `coupon_discount = round_paisa(line.after_product_discount × coupon.percent / 100)` and `taxable_amount = line.after_product_discount - coupon_discount`.
   - (If no coupon is provided, `coupon_discount = Decimal("0.00")` and `taxable_amount = line.after_product_discount`.)
7. **Compute GST per line**:
   - Look up `gst_rate` for `line.product.category`.
   - `gst_amount = round_paisa(taxable_amount × gst_rate / 100)`.
   - `line_total = taxable_amount + gst_amount`.
8. **Aggregate invoice totals**:
   - Sum each rounded line field (`base_amount`, `product_discount`, `after_product_discount`, `coupon_discount`, `taxable_amount`, `gst_amount`, `line_total`) to produce the `Invoice`.

### 4.2 Worked Numeric Example

**Cart**:
- **Line 1**: Hybrid Paddy Seeds (`seeds`), `₹500.00 × 3` → `base_amount = ₹1,500.00`
- **Line 2**: Knapsack Sprayer (`small_tools`), `₹2,000.00 × 1` → `base_amount = ₹2,000.00`

**Rules**:
- `R01`: 10% on `seeds`, priority `1`, `exclusive=False`
- `R02`: 5% on `seeds`, priority `2`, `exclusive=False`
- `R03`: 15% on `small_tools`, priority `1`, `exclusive=True`
- `R04`: 5% on `small_tools`, priority `2`, `exclusive=False`

**Coupon**: `FPO10` — `10%`, `min_order_value = ₹2,500.00`, `expiry_date = 31/12/2026` (evaluated on `16/12/2026` IST).

**Step-by-step intermediate values**:
1. **Product discounts**:
   - **Line 1**: `R01` then `R02` compound → `1500.00 × 0.90 × 0.95 = 1282.50`.
     - `product_discount = ₹217.50`, `after_product_discount = ₹1,282.50`.
   - **Line 2**: `R03` applies (`exclusive=True`), so `R04` is skipped → `2000.00 × 0.85 = 1700.00`.
     - `product_discount = ₹300.00`, `after_product_discount = ₹1,700.00`.
2. **Subtotal after product discounts**:
   - `1282.50 + 1700.00 = ₹2,982.50`.
3. **Coupon validation & per-line application**:
   - `16/12/2026 <= 31/12/2026` (valid) and `₹2,982.50 >= ₹2,500.00` (meets minimum).
   - **Line 1**: `1282.50 × 0.10 = 128.25` → `coupon_discount = ₹128.25`, `taxable_amount = ₹1,154.25`.
   - **Line 2**: `1700.00 × 0.10 = 170.00` → `coupon_discount = ₹170.00`, `taxable_amount = ₹1,530.00`.
4. **GST per line**:
   - **Line 1** (`seeds`, 5%): `1154.25 × 0.05 = 57.7125` → `ROUND_HALF_UP` → `gst_amount = ₹57.71`, `line_total = ₹1,211.96`.
   - **Line 2** (`small_tools`, 12%): `1530.00 × 0.12 = 183.60` → `gst_amount = ₹183.60`, `line_total = ₹1,713.60`.
5. **Invoice totals** (sum of rounded line values):
   - `base_subtotal`: `₹3,500.00`
   - `total_product_discount`: `₹517.50`
   - `subtotal_after_discounts`: `₹2,982.50`
   - `total_coupon_discount`: `₹298.25`
   - `taxable_total`: `₹2,684.25`
   - `total_gst`: `₹241.31`
   - `grand_total`: `₹2,925.56`

### 4.3 Discount Engine
- **Matching**: A `DiscountRule` matches a `Product` when `product.category` is in `rule.categories` or `product.id` is in `rule.product_ids`.
- **Ordering**: Matching rules are sorted deterministically by `(priority, id.casefold(), id)` ascending (lower priority number first; ties broken alphabetically by `id`).
- **Exclusivity**: If any matching rule has `exclusive=True`, only the **first** exclusive rule in that sorted order applies to the line; all other product discount rules are skipped (cart-level coupons can still apply).
- **Compounding without intermediate rounding**: Selected rules compound sequentially inside a 50-digit local `Decimal` context via `remaining = remaining * (100 - percent) / 100` with no intermediate rounding between rules.
- **Single rounding at the end**: The total line discount is rounded once via `round_money(gross - remaining)` (`ROUND_HALF_UP` to nearest paisa), and `discounted_amount = gross - discount_amount` so both always sum exactly to `gross`.

### 4.4 Coupons and GST
- **Expiry check**: Coupons are valid through the entire `expiry_date` in IST (`Asia/Kolkata`); a coupon is expired only when the current IST date is strictly after `expiry_date`.
- **Minimum order check**: `min_order_value` is checked against the cart subtotal **after** product discounts and **before** the coupon and GST.
- **Per-line coupon allocation**: The coupon percentage is applied to each line's `discounted_amount` and rounded (`ROUND_HALF_UP`), yielding `taxable_amount = discounted_amount - coupon_amount`.
- **Per-line GST**: GST is computed per line on `taxable_amount` using the product category's configured slab rate, then rounded (`ROUND_HALF_UP`) to the nearest paisa.

### 4.5 Pricing Pipeline
`price_cart` orchestrates the end-to-end calculation in 7 deterministic steps:
1. **Merge & validate cart**: `merge_cart_lines` combines duplicate `product_id` entries (preserving first-seen order) and rejects empty carts (`InvalidCartError`). Unknown product IDs raise `UnknownProductError`.
2. **Product discounts**: Run `discount_line` per line to obtain `gross_amount`, `applied_rule_ids`, `discount_amount`, and `discounted_amount`.
3. **Post-discount subtotal**: Sum `discounted_amount` across all lines.
4. **Coupon validation**: If `coupon_code` is not `None`, look up via `find_coupon` (blank strings raise `CouponNotFoundError`) and check expiry/minimum via `validate_coupon`.
5. **Per-line coupon allocation**: Compute `coupon_amount = coupon_discount_amount(discounted_amount, coupon)` (or `0.00`) and `taxable_amount = discounted_amount - coupon_amount`.
6. **Per-line GST**: Look up `gst_rate_for(product.category, config.gst_slabs)`, compute `gst_amount = calculate_gst(taxable_amount, rate)`, and set `line_total = taxable_amount + gst_amount`.
7. **Invoice aggregation**: Sum all rounded line values with `sum(..., Decimal("0.00"))` and record the canonical uppercase `coupon_code` (or `None`).

**Invariants**:
- Per line: `gross_amount - discount_amount == discounted_amount`
- Per line: `discounted_amount - coupon_amount == taxable_amount`
- Per line: `taxable_amount + gst_amount == line_total`
- Invoice: `grand_total == taxable_total + total_gst == sum(line.line_total)`

**Error cases**: `InvalidCartError` (empty cart), `UnknownProductError` (missing product ID), `CouponNotFoundError` (blank/unknown code), `CouponExpiredError`, and `CouponMinimumNotMetError`.

---

## 5. Edge Cases Checklist

- [ ] **Empty cart**: Reject with a clear validation error.
- [ ] **Zero or negative quantity**: Reject `quantity <= 0` (and boolean values).
- [ ] **Expired coupon (including today & IST vs UTC boundary)**: Coupon expiring today is valid until `23:59:59` IST; e.g., `01:00` IST on `17/12/2026` is `19:30` UTC on `16/12/2026`, so expiry must be checked in `Asia/Kolkata`, not UTC.
- [ ] **Subtotal just below or exactly at coupon minimum**: `subtotal == min_order_value` succeeds; `subtotal == min_order_value - 0.01` fails.
- [ ] **Multiple matching rules with different priorities**: Lower priority number applies first; ties break alphabetically by `id`.
- [ ] **Exclusive rule plus a coupon**: Exclusive rule blocks further product discounts on that line, but the cart coupon still applies.
- [ ] **Unknown category or missing GST rate**: Fail fast during config validation or pricing.
- [ ] **Percent over 100 or non-positive in config**: Reject `percent <= 0` or `percent > 100`.
- [ ] **Half-paisa rounding**: `0.005` rounds up to `0.01` (`ROUND_HALF_UP`), never banker's rounding.
- [ ] **Very large lakh/crore totals**: Exact `Decimal` arithmetic and Indian digit grouping (`12,34,567.89`) without precision loss.
- [ ] **Malformed JSON or missing required fields**: Raise a structured configuration error with field context.
- [ ] **Duplicate rule IDs or coupon codes**: Reject duplicates during config loading.
- [ ] **Float values in config**: Reject or parse numbers directly as `Decimal` (`parse_float=Decimal`) so binary float inaccuracies never enter the engine.

---

## 6. Why `Decimal`

Binary floating-point numbers (`float`) cannot represent base-10 fractions accurately (for example, `0.1 + 0.2 != 0.3` in IEEE 754 binary float), which causes silent paisa drift in financial calculations. In addition, Python's built-in `round()` uses round-half-to-even (banker's rounding), which does not match standard commercial invoicing rules. Therefore, all money and percentage calculations use `decimal.Decimal` with explicit `ROUND_HALF_UP` quantization to `Decimal("0.01")`.

---

## 7. India-Locale Rules

- **Currency symbol**: `₹` (Indian Rupee).
- **Digit grouping**: Indian numbering system — first group of 3 digits on the right, then groups of 2 digits (e.g., `₹12,34,567.89`).
- **Short form**: From `1,00,000` (1 lakh) upward, format compactly such as `Rs 12.35 lakh` and `Rs 1.25 crore`.
- **Dates**: `DD/MM/YYYY` format (e.g., `16/12/2026`).
- **Time zone**: Indian Standard Time (`IST`) via `zoneinfo.ZoneInfo("Asia/Kolkata")`, backed by the `tzdata` package on Windows.

---

## 8. Planned Module Layout & Roadmap

### 8.1 Module Layout
```text
Farmer-Pricing-Engine/
├── DESIGN.md                        # Architecture and design specification
├── README.md                        # Project overview and usage guide
├── requirements.txt                 # Pinned runtime and test dependencies
├── pytest.ini                       # Pytest configuration (testpaths=tests, pythonpath=src)
├── .gitignore                       # Python/IDE/venv ignores
├── data/                            # Sample JSON pricing configs
├── src/pricing_engine/
│   ├── __init__.py                  # Package metadata and version
│   ├── exceptions.py                # Domain, config, and validation exceptions
│   ├── money.py                     # Decimal helpers and ROUND_HALF_UP paisa rounding
│   ├── formatting_in.py             # Indian currency, lakh/crore grouping, and short forms
│   ├── dates_in.py                  # IST timezone helpers and DD/MM/YYYY parsing/formatting
│   ├── models/                      # Dataclasses for Product, CartLine, Rule, Coupon, Invoice
│   ├── config/                      # JSON config loader and strict schema/value validator
│   ├── engine/                      # Discount resolver, coupon/GST calculators, pricing pipeline
│   └── api/                         # Flask HTTP API endpoints and serializers
└── tests/                           # Pytest test suite
```

### 8.2 12-Step, 6-Day Roadmap

| Day | Steps | Focus | Status |
| --- | --- | --- | --- |
| **Day 1** | Steps 1–2 | Requirements alignment, design note (`DESIGN.md`) | ✅ Done |
| **Day 2** | Steps 3–4 | Project setup, money and India-locale utilities (`money.py`, `formatting_in.py`, `dates_in.py`) | ✅ Done |
| **Day 3** | Steps 5–6 | Config schema and domain models (`models/`), JSON loader and validator (`config/`) | ✅ Done |
| **Day 4** | Steps 7–8 | Discount engine, coupon validation, and GST calculation (`engine/`) | ✅ Done |
| **Day 5** | Steps 9–10 | End-to-end pricing pipeline and Flask API (`api/`), 25+ `pytest` unit and integration tests | ✅ Done |
| **Day 6** | Steps 11–12 | `README.md` documentation and polish, final test run and submission | ✅ Done |

---

## 9. Config File Schema

The engine loads pricing rules from a UTF-8 JSON file matching this structure:

```json
{
  "gst_slabs": {
    "seeds": 5,
    "fertilizer": 5
  },
  "products": [
    {
      "id": "SEED-WHEAT",
      "name": "Wheat Seed HD-2967 (40 kg)",
      "category": "seeds",
      "unit_price": 2200
    }
  ],
  "discount_rules": [
    {
      "id": "SEASON-SEEDS",
      "name": "Seasonal Seeds Discount",
      "percent": 10,
      "categories": ["seeds"],
      "product_ids": [],
      "priority": 10,
      "exclusive": false
    }
  ],
  "coupons": [
    {
      "code": "RABI2026",
      "percent": 10,
      "expiry_date": "31/12/2026",
      "min_order_value": 10000
    }
  ]
}
```

### Schema Rules
- **Required top-level keys**: `gst_slabs`, `products`, `discount_rules`, `coupons`. Unknown keys at any level are rejected.
- **Required item fields**: All fields shown above are required except `categories`, `product_ids` (default `[]`), and `exclusive` (default `false`) on `discount_rules`; at least one of `categories` or `product_ids` must be non-empty.
- **Numbers**: Accepted as JSON numbers (parsed directly via `Decimal`) or numeric strings; `NaN`, `Infinity`, and booleans are rejected.
- **Dates**: `expiry_date` must be a strict `DD/MM/YYYY` string.
- **Uniqueness & References**: Duplicate JSON keys, product IDs, rule IDs, and case-insensitive coupon codes are rejected; every product category and discount rule category/product reference must exist in `gst_slabs` / `products`.

---

## 10. Flask API

### 10.1 Endpoints
| Method & Path | Purpose | Success Status |
| --- | --- | --- |
| `GET /health` | Service health check (`{"status": "ok"}`) | `200` |
| `GET /products` | List configured products with INR formatting and GST rates | `200` |
| `GET /coupons` | List configured coupons with IST expiry status | `200` |
| `POST /price` | Price a cart (`items` + optional `coupon_code`) into an invoice | `200` |

### 10.2 `POST /price` Example (`RABI2026`)
**Request**:
```json
{
  "items": [
    {"product_id": "SEED-WHEAT", "quantity": 10},
    {"product_id": "MACH-TRACTOR", "quantity": 1}
  ],
  "coupon_code": "RABI2026"
}
```

**Response** (`200 OK`, abbreviated totals):
```json
{
  "invoice_date": "18/12/2026",
  "currency": "INR",
  "coupon_code": "RABI2026",
  "lines": ["..."],
  "totals": {
    "gross_total": {"value": "672000.00", "display": "₹6,72,000.00", "short": "₹6.72 lakh"},
    "total_discount": {"value": "22690.00", "display": "₹22,690.00", "short": "₹22,690.00"},
    "subtotal_after_discount": {"value": "649310.00", "display": "₹6,49,310.00", "short": "₹6.49 lakh"},
    "total_coupon_discount": {"value": "64931.00", "display": "₹64,931.00", "short": "₹64,931.00"},
    "taxable_total": {"value": "584379.00", "display": "₹5,84,379.00", "short": "₹5.84 lakh"},
    "total_gst": {"value": "102987.45", "display": "₹1,02,987.45", "short": "₹1.03 lakh"},
    "grand_total": {"value": "687366.45", "display": "₹6,87,366.45", "short": "₹6.87 lakh"}
  }
}
```

### 10.3 Error Mapping
All errors return `{"error": {"type": "<ExceptionClassName>", "message": "<text>"}}`:

| Exception / Condition | HTTP Status |
| --- | --- |
| `BadRequestError`, `InvalidCartError` (excluding `UnknownProductError`), other `PricingEngineError` | `400` |
| `UnknownProductError`, `CouponNotFoundError`, `CouponExpiredError`, `CouponMinimumNotMetError` | `422` |
| `HTTPException` (`404`, `405`, etc.) | Exception's HTTP status |
| Unhandled `Exception` | `500` (`"Unexpected server error"`) |
