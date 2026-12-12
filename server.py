"""Локальный прототип дашборда Wildberries и Ozon."""

import argparse
import json
from collections import Counter
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from urllib.parse import urlsplit

from analyst1 import KEY_FIELDS, Thresholds, analyze_sales
from analyst_2 import calculate_metrics
from marketplace_reports import find_reports, normalize_reports


ROOT = Path(__file__).resolve().parent
MAX_UPLOAD_BYTES = 16 * 1024 * 1024


def row_key(row):
    return tuple(row[field] for field in KEY_FIELDS)


def build_dataset(wb_csv, ozon_csv, catalog):
    rows, thresholds = normalize_reports(StringIO(wb_csv), StringIO(ozon_csv), catalog)
    if not rows:
        raise ValueError("В выгрузках нет строк с данными")

    sales, _ = analyze_sales(
        rows, Thresholds.from_catalog_defaults(thresholds), include_order_baseline=True,
    )
    sales_by_key = {row_key(row): row for row in sales}
    inventory_by_key = {row_key(row): row for row in calculate_metrics(rows, thresholds)}
    products = {product["sku"].strip(): product for product in catalog["products"]}
    enriched = []

    for row in rows:
        key = row_key(row)
        sale = sales_by_key[key]
        inventory = inventory_by_key[key]
        product = products[row["sku"]]
        is_wb = row["marketplace"] == "WB"
        unit_profit = sale["profit_per_buyout_rub"]
        enriched.append({
            "date": row["date"],
            "marketplace": "Wildberries" if is_wb else "Ozon",
            "sku": row["sku"],
            "article": "".join(product["wb_id" if is_wb else "ozon_id"].split()),
            "title": product.get("title", row["sku"]),
            "category": product.get("category", "Без категории"),
            "costPrice": row["cost_price"],
            "sellerPrice": row["sale_price"],
            "competitorPrice": row["competitor_price"],
            "commissionRub": row["commission_rub"],
            "logisticsRub": row["logistics_rub"],
            "orders": inventory["orders"],
            "buyouts": inventory["buyouts"],
            "returns": inventory["returns"],
            "stock": inventory["stock"],
            "revenue": sale["revenue_rub"],
            "totalProfit": unit_profit * inventory["buyouts"] if unit_profit is not None else 0,
            "unitProfit": unit_profit,
            "priceIndex": sale["price_index"],
            "prevAvgOrders7d": sale["order_baseline"],
            "salesDropPct": sale["orders_drop_pct"],
            "buyoutRate": inventory["buyout_rate_pct"],
            "returnRate": inventory["return_rate_pct"],
            "avgBuyouts7d": inventory["avg_daily_buyouts_7d"],
            "stockDays": inventory["stock_days"],
        })

    counts = Counter(row["marketplace"] for row in rows)
    return {
        "catalog": catalog,
        "rows": sorted(enriched, key=row_key),
        "etlReport": {
            "wbRowsCount": counts["WB"],
            "ozonRowsCount": counts["Ozon"],
            "totalInputRows": len(rows),
            "totalOutputRows": len(rows),
            "lostRows": 0,
            "unmatchedArticles": [],
            "isHealthy": True,
        },
        "source": "python",
    }


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, data_dir, **kwargs):
        self.data_dir = data_dir
        super().__init__(*args, directory=str(ROOT / "frontend" / "dist"), **kwargs)

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path != "/api/dataset":
            if path == "/" and not (ROOT / "frontend" / "dist" / "index.html").is_file():
                self.send_error(503, "Build frontend first: npm run build --prefix frontend")
            else:
                super().do_GET()
            return

        try:
            wb_path, ozon_path, catalog_path = find_reports(self.data_dir)
            sources = {
                "wbCsv": wb_path.read_text(encoding="utf-8-sig"),
                "ozonCsv": ozon_path.read_text(encoding="utf-8-sig"),
            }
            catalog = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
            dataset = build_dataset(sources["wbCsv"], sources["ozonCsv"], catalog)
            self.send_json({**dataset, "rawSources": sources})
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.send_json({"error": str(error)}, status=422)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/dataset":
            self.send_json({"error": "Маршрут не найден"}, status=404)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json({"error": "Ожидается JSON"}, status=415)
            return

        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_UPLOAD_BYTES:
                self.send_json({"error": "Размер запроса должен быть от 1 байта до 16 МБ"}, status=413)
                return
            data = json.loads(self.rfile.read(size))
            self.send_json(build_dataset(data["wbCsv"], data["ozonCsv"], data["catalog"]))
        except (ValueError, KeyError, TypeError) as error:
            self.send_json({"error": str(error)}, status=422)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "task")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    handler = partial(DashboardHandler, data_dir=args.data_dir)

    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Дашборд: http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
