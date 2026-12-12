import argparse
import csv
import json
import math
from dataclasses import dataclass, replace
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
REPORT_PATTERNS = ("wb_sales_export*.csv", "ozon_sales_export*.csv", "catalog_and_thresholds*.json")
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
    orders_drop_pct: float = 30.0
    order_baseline_days: int = 7
    price_index_low: float = 0.85
    price_index_high: float = 1.15

    @classmethod
    def from_catalog_defaults(cls, defaults: Mapping) -> "Thresholds":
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
    is_competitor_price = field == "competitor_price"
    if is_competitor_price and raw in (None, ""):
        return None
    value = float(raw)
    if is_competitor_price and math.isnan(value):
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


def _normalize_marketplace_row(row: dict, marketplace: str, products: Mapping) -> dict:
    source_sku = row.pop("source_sku").strip()
    product = products.get(source_sku)
    if product is None:
        raise ValueError(f"SKU {source_sku!r} is missing from the catalog")

    report_date = row["date"]
    commission = row.pop("commission")
    if marketplace == "WB":
        day = datetime.strptime(report_date, "%d.%m.%Y").date()
        revenue = _read_number(row, "bought_qty") * _read_number(row, "sale_price")
        commission = revenue * float(commission) / 100
    else:
        day = date.fromisoformat(report_date)

    row.update(
        date=day.isoformat(),
        marketplace=marketplace,
        sku=product["sku"].strip(),
        cost_price=product["cost_price"],
        commission_rub=commission,
    )
    for field in NUMERIC_FIELDS:
        row[field] = _read_number(row, field)
    row["returned_qty"] = int(row["returned_qty"])
    row["stock_qty"] = int(row["stock_qty"])
    return row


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
            source_sku = "".join(row.pop("source_sku").split())
            if source_sku not in products:
                raise ValueError(f"SKU {source_sku!r} is missing from the catalog")
            product = products[source_sku]
            date_text = row["date"].strip()
            day = datetime.strptime(date_text, "%d.%m.%Y").date() if is_wb else date.fromisoformat(date_text)
            row["date"] = day.isoformat()
            row["marketplace"] = marketplace
            row["sku"] = product["sku"].strip()
            row["cost_price"] = product["cost_price"]
            row["commission_rub"] = row.pop("commission")
            for field in NUMERIC_FIELDS:
                row[field] = _read_number(row, field)
            if is_wb:
                revenue = row["bought_qty"] * row["sale_price"]
                row["commission_rub"] = revenue * row["commission_rub"] / 100
                if not math.isfinite(row["commission_rub"]):
                    raise ValueError("commission_rub must be finite")
            row["returned_qty"] = int(row["returned_qty"])
            row["stock_qty"] = int(row["stock_qty"])
            rows.append(_normalize_marketplace_row(row, marketplace, products))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{marketplace} CSV line {reader.line_num}: {error}") from error
    return rows


def load_marketplace_reports(
    wb_csv: TextIO, ozon_csv: TextIO, catalog_json: TextIO,
) -> tuple[list[dict], dict]:
    """Возвращает общие строки и словарь default_thresholds из JSON.

    Откройте исходные файлы с кодировкой utf-8-sig. В выгрузке Ozon
    delivered_cnt соответствует выкупам. Возвраты и остатки передаются
    в общей таблице для расчётов второго аналитика.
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
            source_id = "".join(product[id_field].split())
            if not source_id or source_id in by_id:
                raise ValueError(f"Invalid or duplicate catalog {id_field}: {source_id!r}")
            by_id[source_id] = product
        rows.extend(_read_marketplace(stream, marketplace, by_id))
    return rows, defaults


def load_reports_from_paths(
    wb_path: Path, ozon_path: Path, catalog_path: Path,
) -> tuple[list[dict], dict]:
    with wb_path.open(encoding="utf-8-sig", newline="") as wb, \
            ozon_path.open(encoding="utf-8-sig", newline="") as ozon, \
            catalog_path.open(encoding="utf-8-sig") as catalog:
        return load_marketplace_reports(wb, ozon, catalog)


def analyze_sales(
    rows: Iterable[Mapping],
    thresholds: Thresholds = Thresholds(),
) -> tuple[list[dict], list[dict]]:


def _group_sales_by_day(rows: Iterable[Mapping]) -> dict:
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
    return groups


def _daily_metrics(sale: Mapping) -> dict:
    bought = sale["bought_qty"]
    revenue = bought * sale["sale_price"]
    profit = (
        revenue - sale["commission_rub"] - sale["logistics_rub"]
        - bought * sale["cost_price"]
    )
    competitor_price = sale["competitor_price"]
    return {
        "revenue_rub": revenue,
        "profit_per_buyout_rub": profit / bought if bought else None,
        "price_index": sale["sale_price"] / competitor_price if competitor_price else None,
    }


def _price_alert(price_index, thresholds: Thresholds):
    if price_index is None:
        return None
    if price_index < thresholds.price_index_low:
        rule, limit = "price_index_low", thresholds.price_index_low
    elif price_index > thresholds.price_index_high:
        rule, limit = "price_index_high", thresholds.price_index_high
    else:
        return None
    return {
        "rule": rule, "value": price_index, "threshold": limit,
        "reference_value": None,
    }


def _order_drop_alert(day: date, sales_by_day: Mapping, thresholds: Thresholds):
    previous_orders = []
    for offset in range(1, thresholds.order_baseline_days + 1):
        previous_sale = sales_by_day.get(day - timedelta(days=offset))
        if previous_sale is None:
            return None
        previous_orders.append(previous_sale["ordered_qty"])

    baseline = mean(previous_orders)
    if baseline <= 0:
        return None
    current_orders = sales_by_day[day]["ordered_qty"]
    drop_pct = (baseline - current_orders) * 100 / baseline
    if drop_pct < thresholds.orders_drop_pct:
        return None
    return {
        "rule": "orders_drop", "value": drop_pct, "threshold": thresholds.orders_drop_pct,
        "reference_value": baseline,
    }


def analyze_sales(
    rows: Iterable[Mapping],
    thresholds: Thresholds = Thresholds(),
) -> tuple[list[dict], list[dict]]:
    groups = _group_sales_by_day(rows)
    metrics, alerts = [], []
    for (marketplace, sku), sales_by_day in sorted(groups.items()):
        for day, sale in sorted(sales_by_day.items()):
            key = {"date": day.isoformat(), "marketplace": marketplace, "sku": sku}
            daily = _daily_metrics(sale)
            metrics.append({**key, **daily})

            price_alert = _price_alert(daily["price_index"], thresholds)
            if price_alert is not None:
                alerts.append({**key, **price_alert})
            order_alert = _order_drop_alert(day, sales_by_day, thresholds)
            if order_alert is not None:
                alerts.append({**key, **order_alert})
    return metrics, alerts


def _parse_args():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input_csv", type=Path, nargs="?", help="Готовая общая таблица CSV")
    parser.add_argument("--input-dir", type=Path, help="Папка с тремя исходными файлами. По умолчанию Downloads")
    parser.add_argument("--wb", type=Path, help="Путь к исходной выгрузке WB")
    parser.add_argument("--ozon", type=Path, help="Путь к исходной выгрузке Ozon")
    parser.add_argument("--catalog", type=Path, help="Путь к справочнику JSON")
    parser.add_argument("--delimiter", default=",", help="Разделитель готовой общей таблицы")
    parser.add_argument("--output-dir", type=Path, default=Path("analyst1_results"), help="Папка для двух отчётов")
    parser.add_argument("--orders-drop-pct", type=float, help="Порог падения заказов в процентах")
    parser.add_argument("--order-baseline-days", type=int, help="Длина окна сравнения в днях")
    parser.add_argument("--price-index-low", type=float, help="Нижний порог индекса цен")
    parser.add_argument("--price-index-high", type=float, help="Верхний порог индекса цен")
    args = parser.parse_args()

    explicit_paths = (args.wb, args.ozon, args.catalog)
    if any(explicit_paths) and not all(explicit_paths):
        parser.error("Укажи все три параметра: --wb, --ozon и --catalog")
    if sum((bool(args.input_csv), bool(args.input_dir), all(explicit_paths))) > 1:
        parser.error("Выбери один способ загрузки: общая таблица, папка или три пути к файлам")
    return parser, args


def _find_reports(folder: Path) -> tuple[Path, ...]:
    reports = []
    for pattern in REPORT_PATTERNS:
        matches = [path for path in folder.glob(pattern) if path.is_file()]
        if not matches:
            raise ValueError(f"В папке {folder} нет файла {pattern}")
        if len(matches) > 1:
            raise ValueError(
                f"В папке {folder} несколько файлов {pattern}. "
                "Укажи нужные файлы через --wb, --ozon и --catalog."
            )
        reports.append(matches[0])
    return tuple(reports)


def _read_normalized_csv(path: Path, delimiter: str) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter=delimiter)
        missing = set(KEY_FIELDS + NUMERIC_FIELDS).difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"В общей таблице нет столбцов {', '.join(sorted(missing))}")
        return list(reader)


def _load_input(args):
    if args.input_csv is not None:
        rows = _read_normalized_csv(args.input_csv, args.delimiter)
        return rows, Thresholds(), (args.input_csv,)

    source_paths = (args.wb, args.ozon, args.catalog)
    if args.wb is None:
        source_paths = _find_reports(args.input_dir or Path.home() / "Downloads")

    wb_path, ozon_path, catalog_path = source_paths
    with wb_path.open(encoding="utf-8-sig", newline="") as wb, \
            ozon_path.open(encoding="utf-8-sig", newline="") as ozon, \
            catalog_path.open(encoding="utf-8-sig") as catalog:
        rows, catalog_defaults = load_marketplace_reports(wb, ozon, catalog)
    return rows, Thresholds.from_catalog_defaults(catalog_defaults), source_paths


def _write_reports(folder: Path, metrics, alerts, source_paths):
    reports = (
        (folder / "analyst1_metrics.csv", METRIC_FIELDS, metrics),
        (folder / "analyst1_alerts.csv", ALERT_FIELDS, alerts),
    )
    sources = {path.resolve() for path in source_paths}
    if any(path.resolve() in sources for path, _, _ in reports):
        raise ValueError("Путь к отчёту совпадает с одним из исходных файлов")
    folder.mkdir(parents=True, exist_ok=True)
    for path, fields, records in reports:
        with path.open("w", encoding="utf-8-sig", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records)


def main():
    parser, args = _parse_args()
    try:
        if args.input_csv is None:
            rows, catalog_defaults = load_reports_from_paths(args.wb, args.ozon, args.catalog)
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
        rows, defaults, source_paths = _load_input(args)
        overrides = {
            field: value
            for field, value in vars(args).items()
            if field in vars(defaults) and value is not None
        }
        metrics, alerts = analyze_sales(rows, replace(defaults, **overrides))
        _write_reports(args.output_dir, metrics, alerts, source_paths)
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        parser.exit(2, f"Ошибка: {error}\n")
    print(
        f"Строк с метриками: {len(metrics)}. Срабатываний: {len(alerts)}. "
        f"Отчёты: {args.output_dir.resolve()}"
    )


if __name__ == "__main__":
    main()
