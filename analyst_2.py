"""Дневные показатели выкупов, возвратов и остатков для WB и Ozon."""

import argparse
import csv
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from marketplace_reports import load_reports_from_paths


def find_file(folder, stem, extension):
    # В учебных файлах после основного имени есть описание в скобках.
    exact = folder / f"{stem}{extension}"
    if exact.is_file():
        return exact
    return next(folder.glob(f"{stem} (*){extension}"))


def average_weekly_buyouts(daily_sales, day):
    # Отчётный день входит в окно. Для пропущенного дня среднее не считаем.
    week = [day - timedelta(days=offset) for offset in range(7)]
    if not all(date_in_week in daily_sales for date_in_week in week):
        return None
    return sum(daily_sales[date_in_week]["bought_qty"] for date_in_week in week) / 7


def calculate_metrics(rows, thresholds):
    """Рассчитать метрики по строкам из общего загрузчика."""
    sales = defaultdict(dict)
    for row in rows:
        day = date.fromisoformat(row["date"])
        sales[row["marketplace"], row["sku"]][day] = row

    report = []
    for (marketplace, sku), daily_sales in sales.items():
        for day, row in daily_sales.items():
            orders = row["ordered_qty"]
            buyouts = row["bought_qty"]
            returns = row["returned_qty"]
            stock = row["stock_qty"]
            buyout_rate = 100 * buyouts / orders if orders else None
            return_rate = 100 * returns / orders if orders else None

            average_buyouts = average_weekly_buyouts(daily_sales, day)

            alerts = []
            if return_rate is not None and return_rate > thresholds["max_return_rate_pct"]:
                alerts.append("high_return_rate")

            stock_days = None
            if stock == 0:
                stock_days = 0.0
                alerts.append("out_of_stock")
            elif average_buyouts:
                stock_days = stock / average_buyouts
                if stock_days < thresholds["min_stock_days"]:
                    alerts.append("low_stock")

            report.append({
                "date": row["date"],
                "marketplace": marketplace,
                "sku": sku,
                "orders": orders,
                "buyouts": buyouts,
                "returns": returns,
                "stock": stock,
                "buyout_rate_pct": buyout_rate,
                "return_rate_pct": return_rate,
                "avg_daily_buyouts_7d": average_buyouts,
                "stock_days": stock_days,
                "alerts": "|".join(alerts),
            })

    return sorted(report, key=lambda row: (row["date"], row["marketplace"], row["sku"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("task"), help="Папка с CSV и JSON")
    parser.add_argument("--output", type=Path, default=Path("analyst_2_metrics.csv"), help="Путь к отчёту")
    args = parser.parse_args()

    rows, thresholds = load_reports_from_paths(
        find_file(args.data_dir, "wb_sales_export", ".csv"),
        find_file(args.data_dir, "ozon_sales_export", ".csv"),
        find_file(args.data_dir, "catalog_and_thresholds", ".json"),
    )
    report = calculate_metrics(rows, thresholds)

    with args.output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(report[0]))
        writer.writeheader()
        writer.writerows(report)

    print(f"Отчёт сохранён в {args.output}. Строк: {len(report)}.")


if __name__ == "__main__":
    main()
