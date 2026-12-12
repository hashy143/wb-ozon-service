"""Sales and price analysis for WB and Ozon reports (Python 3.9+).

Use load_marketplace_reports to normalize the two original CSVs with the
catalog JSON. It also exposes the original thresholds for the whole team.
Call analyze_sales with an iterable of dictionaries, one per date,
marketplace and SKU. Dates must be ISO strings or date/datetime objects.
All prices are per unit, and commission_rub and logistics_rub are totals
for the row. Input rows can also contain fields used by other analysts.

The function returns (daily_metrics, alerts). Both are lists of dictionaries
with date, marketplace and sku keys. Merge metrics by those keys and append
alerts to the other analyst's alert list. Output dates are ISO strings.
"""

import argparse
import csv
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Iterable, Mapping, TextIO


KEY_FIELDS = ("date", "marketplace", "sku")
NUMERIC_FIELDS = (
    "ordered_qty", "bought_qty", "sale_price", "competitor_price",
    "commission_rub", "logistics_rub", "cost_price",
)
METRIC_FIELDS = KEY_FIELDS + ("revenue_rub", "profit_per_buyout_rub", "price_index")
ALERT_FIELDS = KEY_FIELDS + (
    "rule", "value", "threshold", "reference_value",
)
WB_COLUMNS = {
    "date": "Дата",
    "source_sku": "Артикул_WB",
    "ordered_qty": "Заказано_шт",
    "bought_qty": "Выкуплено_шт",
    "returned_qty": "Возвраты_шт",
    "stock_qty": "Остаток_склад_шт",
    "sale_price": "Цена_со_скидкой_руб",
    "competitor_price": "Цена_конкурента_руб",
    "commission": "Комиссия_МП_проц",
    "logistics_rub": "Логистика_итого_руб",
}
OZON_COLUMNS = {
    "date": "report_date",
    "source_sku": "ozon_sku",
    "ordered_qty": "orders_cnt",
    "bought_qty": "delivered_cnt",
    "returned_qty": "returned_cnt",
    "stock_qty": "stock_balance",
    "sale_price": "seller_price",
    "competitor_price": "market_benchmark_price",
    "commission": "commission_rub",
    "logistics_rub": "logistics_rub",
}


@dataclass(frozen=True)
class Thresholds:
    """Defaults for normalized input without a catalog."""

    orders_drop_pct: float = 30.0
    order_baseline_days: int = 7
    price_index_low: float = 0.85
    price_index_high: float = 1.15

    @classmethod
    def from_catalog_defaults(cls, defaults: Mapping) -> "Thresholds":
        """Map the catalog keys used by the sales and price rules."""
        return cls(
            orders_drop_pct=float(defaults["sales_drop_pct"]),
            price_index_low=float(defaults["price_index_min"]),
            price_index_high=float(defaults["price_index_max"]),
        )

    def __post_init__(self):
        if not 0 < self.orders_drop_pct <= 100:
            raise ValueError("orders_drop_pct must be in (0, 100]")
        if type(self.order_baseline_days) is not int or self.order_baseline_days < 1:
            raise ValueError("order_baseline_days must be a positive integer")
        if not (0 < self.price_index_low < self.price_index_high < math.inf):
            raise ValueError("Price bounds must be finite and satisfy 0 < low < high")


def _read_number(row: Mapping, field: str):
    raw = row[field]
    if field == "competitor_price" and (raw is None or raw == ""):
        return None
    value = float(raw)
    if field == "competitor_price" and math.isnan(value):
        return None
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite")
    if field in ("ordered_qty", "bought_qty"):
        if value < 0 or not value.is_integer():
            raise ValueError(f"{field} must be a nonnegative integer")
        return int(value)
    if field in ("sale_price", "competitor_price", "cost_price") and value < 0:
        raise ValueError(f"{field} must be nonnegative")
    return value


def _read_marketplace(
    source: TextIO, marketplace: str, products: Mapping,
) -> list[dict]:
    is_wb = marketplace == "WB"
    columns = WB_COLUMNS if is_wb else OZON_COLUMNS
    reader = csv.DictReader(source, delimiter=";" if is_wb else ",")
    missing = set(columns.values()).difference(reader.fieldnames or [])
    if missing:
        raise ValueError(f"{marketplace}: missing CSV columns: {', '.join(sorted(missing))}")

    rows = []
    for raw in reader:
        try:
            row = {field: raw[column] for field, column in columns.items()}
            if None in raw or any(value is None for value in row.values()):
                raise ValueError("unexpected number of fields")
            source_sku = row.pop("source_sku").strip()
            if source_sku not in products:
                raise ValueError(f"SKU {source_sku!r} is missing from the catalog")
            product = products[source_sku]
            row["date"] = (
                datetime.strptime(row["date"], "%d.%m.%Y").date() if is_wb
                else date.fromisoformat(row["date"])
            ).isoformat()
            row["marketplace"] = marketplace
            row["sku"] = product["sku"].strip()
            row["cost_price"] = product["cost_price"]
            commission = row.pop("commission")
            if is_wb:
                revenue = _read_number(row, "bought_qty") * _read_number(row, "sale_price")
                commission = revenue * float(commission) / 100
            row["commission_rub"] = commission
            for field in NUMERIC_FIELDS:
                row[field] = _read_number(row, field)
            row["returned_qty"] = int(row["returned_qty"])
            row["stock_qty"] = int(row["stock_qty"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{marketplace} CSV line {reader.line_num}: {error}") from error
        rows.append(row)
    return rows


def load_marketplace_reports(
    wb_csv: TextIO, ozon_csv: TextIO, catalog_json: TextIO,
) -> tuple[list[dict], dict]:
    """Return normalized rows and the full default_thresholds mapping.

    Open the source streams as UTF-8-sig. Ozon delivered_cnt is the
    buyout count for these reports. Returned quantities and stock are
    carried through so a second module can use the same normalized rows.
    """
    catalog = json.load(catalog_json)
    products = catalog["products"]
    defaults = catalog["default_thresholds"]
    rows = []
    for stream, marketplace, id_field in (
        (wb_csv, "WB", "wb_id"), (ozon_csv, "Ozon", "ozon_id"),
    ):
        by_id = {}
        for product in products:
            source_id = product[id_field].strip()
            if not source_id or source_id in by_id:
                raise ValueError(f"Invalid or duplicate catalog {id_field}: {source_id!r}")
            by_id[source_id] = product
        rows.extend(_read_marketplace(stream, marketplace, by_id))
    return rows, defaults


def analyze_sales(
    rows: Iterable[Mapping],
    thresholds: Thresholds = Thresholds(),
) -> tuple[list[dict], list[dict]]:
    """Compute daily metrics and detect order drops and price deviations.

    The order baseline uses the preceding complete window of calendar days
    for the same marketplace and SKU. Missing days or a zero baseline
    suppress the order-drop rule. A zero-order day still counts as a day.
    """
    groups = {}
    for row_number, row in enumerate(rows, start=1):
        try:
            day = row["date"]
            if isinstance(day, datetime):
                day = day.date()
            elif not isinstance(day, date):
                day = date.fromisoformat(day)
            marketplace, sku = row["marketplace"], row["sku"]
            if not all(isinstance(value, str) and value.strip() for value in (marketplace, sku)):
                raise ValueError("marketplace and sku must be nonempty strings")
            group = groups.setdefault((marketplace, sku), {})
            if day in group:
                raise ValueError(f"duplicate key ({day}, {marketplace}, {sku})")
            group[day] = {field: _read_number(row, field) for field in NUMERIC_FIELDS}
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Input row {row_number}: {error}") from error

    metrics, alerts = [], []
    baseline_offsets = [
        timedelta(days=offset)
        for offset in range(1, thresholds.order_baseline_days + 1)
    ]
    for (marketplace, sku), days in sorted(groups.items()):
        orders_by_day = {day: values["ordered_qty"] for day, values in days.items()}
        for day, values in sorted(days.items()):
            key = {"date": day.isoformat(), "marketplace": marketplace, "sku": sku}
            bought = values["bought_qty"]
            revenue = bought * values["sale_price"]
            profit = (
                revenue - values["commission_rub"] - values["logistics_rub"]
                - bought * values["cost_price"]
            )
            competitor_price = values["competitor_price"]
            price_index = values["sale_price"] / competitor_price if competitor_price else None
            metrics.append({
                **key,
                "revenue_rub": revenue,
                "profit_per_buyout_rub": profit / bought if bought else None,
                "price_index": price_index,
            })

            if price_index is not None:
                if price_index < thresholds.price_index_low:
                    alerts.append({
                        **key, "rule": "price_index_low", "value": price_index,
                        "threshold": thresholds.price_index_low, "reference_value": None,
                    })
                elif price_index > thresholds.price_index_high:
                    alerts.append({
                        **key, "rule": "price_index_high", "value": price_index,
                        "threshold": thresholds.price_index_high, "reference_value": None,
                    })

            previous_orders = [
                orders_by_day.get(day - offset) for offset in baseline_offsets
            ]
            if any(orders is None for orders in previous_orders):
                continue
            baseline = mean(previous_orders)
            if baseline <= 0:
                continue
            drop_pct = (baseline - values["ordered_qty"]) * 100 / baseline
            if drop_pct >= thresholds.orders_drop_pct:
                alerts.append({
                    **key, "rule": "orders_drop", "value": drop_pct,
                    "threshold": thresholds.orders_drop_pct, "reference_value": baseline,
                })

    return metrics, alerts


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input_csv", type=Path, nargs="?", help="Normalized CSV, UTF-8")
    parser.add_argument("--wb", type=Path, help="Original WB CSV")
    parser.add_argument("--ozon", type=Path, help="Original Ozon CSV")
    parser.add_argument("--catalog", type=Path, help="Original catalog and thresholds JSON")
    parser.add_argument("--delimiter", default=",", help="Input CSV delimiter")
    parser.add_argument("--output-dir", type=Path, default=Path("analyst1_results"))
    parser.add_argument("--orders-drop-pct", type=float)
    parser.add_argument("--order-baseline-days", type=int)
    parser.add_argument("--price-index-low", type=float)
    parser.add_argument("--price-index-high", type=float)
    args = parser.parse_args()

    original_paths = (args.wb, args.ozon, args.catalog)
    if args.input_csv is not None and not any(original_paths):
        source_paths = (args.input_csv,)
    elif args.input_csv is None and all(original_paths):
        source_paths = original_paths
    else:
        parser.error("Provide either a normalized CSV or all of --wb, --ozon and --catalog")

    try:
        if args.input_csv is None:
            with args.wb.open(encoding="utf-8-sig", newline="") as wb, \
                    args.ozon.open(encoding="utf-8-sig", newline="") as ozon, \
                    args.catalog.open(encoding="utf-8-sig") as catalog:
                rows, catalog_defaults = load_marketplace_reports(wb, ozon, catalog)
            defaults = Thresholds.from_catalog_defaults(catalog_defaults)
        else:
            with args.input_csv.open(encoding="utf-8-sig", newline="") as source:
                reader = csv.DictReader(source, delimiter=args.delimiter)
                missing = set(KEY_FIELDS + NUMERIC_FIELDS).difference(reader.fieldnames or [])
                if missing:
                    raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")
                rows = list(reader)
            defaults = Thresholds()
        overrides = {}
        for field in ("orders_drop_pct", "order_baseline_days", "price_index_low", "price_index_high"):
            override = getattr(args, field)
            overrides[field] = getattr(defaults, field) if override is None else override
        metrics, alerts = analyze_sales(rows, Thresholds(**overrides))
        outputs = (
            ("analyst1_metrics.csv", METRIC_FIELDS, metrics),
            ("analyst1_alerts.csv", ALERT_FIELDS, alerts),
        )
        resolved_sources = {path.resolve() for path in source_paths}
        if any((args.output_dir / name).resolve() in resolved_sources for name, _, _ in outputs):
            raise ValueError("Output file conflicts with input CSV")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, fields, records in outputs:
            with (args.output_dir / name).open("w", encoding="utf-8-sig", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        parser.exit(2, f"Error: {error}\n")
    print(f"{len(metrics)} daily rows, {len(alerts)} alerts -> {args.output_dir}")


if __name__ == "__main__":
    main()
