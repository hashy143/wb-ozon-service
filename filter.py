import argparse
import csv
import json
from io import StringIO
from pathlib import Path

from marketplace_reports import find_reports, normalize_reports


ROOT = Path(__file__).resolve().parent
CSV_COLUMNS = {
    "date": "date",
    "platform": "platform",
    "sku": "sku",
    "article": "article",
    "product_name": "product_name",
    "seller_price": "sale_price",
    "benchmark_price": "competitor_price",
    "orders": "ordered_qty",
    "delivered": "bought_qty",
    "returned": "returned_qty",
    "stock": "stock_qty",
    "commission_rub": "commission_rub",
    "logistics_rub": "logistics_rub",
    "cost_price": "cost_price",
}


def read_sources(folder=ROOT / "task"):
    return tuple(path.read_bytes() for path in find_reports(folder))


def normalize_sources(wb_csv, ozon_csv, catalog_json):
    with (
        StringIO(wb_csv.decode("utf-8-sig"), newline="") as wb,
        StringIO(ozon_csv.decode("utf-8-sig"), newline="") as ozon,
        StringIO(catalog_json.decode("utf-8-sig")) as catalog_file,
    ):
        catalog = json.load(catalog_file)
        rows, thresholds = normalize_reports(wb, ozon, catalog)

    products = {product["sku"].strip(): product for product in catalog["products"]}
    for row in rows:
        product = products[row["sku"]]
        is_wb = row["marketplace"] == "WB"
        row["platform"] = "Wildberries" if is_wb else "Ozon"
        row["article"] = "".join(product["wb_id" if is_wb else "ozon_id"].split())
        row["product_name"] = product.get("title", row["sku"])
    return rows, catalog, thresholds


def marketplace_csv(rows):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(CSV_COLUMNS))
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row[field] for column, field in CSV_COLUMNS.items()})
    return output.getvalue().encode("utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "task")
    parser.add_argument("--output", type=Path, default=Path("marketplace_result.csv"))
    args = parser.parse_args()
    rows, _, _ = normalize_sources(*read_sources(args.data_dir))
    args.output.write_bytes(marketplace_csv(rows))
    print(f"Строк: {len(rows)}. Файл: {args.output}")


if __name__ == "__main__":
    main()
=======
import pandas as pd
import os
import json

# Переходим в папку, где находится скрипт
folder = os.path.dirname(os.path.abspath(__file__))
os.chdir(folder)

# Проверяем файлы
print("Рабочая папка:", folder)
print("Файлы:", os.listdir(folder))

# 1. Читаем файлы
wb = pd.read_csv("wb_sales_export.csv", sep=";")
ozon = pd.read_csv("ozon_sales_export.csv")

with open("catalog_and_thresholds.json", encoding="utf-8") as f:
    catalog = json.load(f)

products = pd.DataFrame(catalog["products"])

# 2. Приводим названия столбцов к общему формату
wb = wb.rename(columns={
    "Дата": "date",
    "Артикул_WB": "article",
    "Наименование": "product_name",
    "Цена_со_скидкой_руб": "seller_price",
    "Цена_конкурента_руб": "benchmark_price",
    "Заказано_шт": "orders",
    "Выкуплено_шт": "delivered",
    "Возвраты_шт": "returned",
    "Остаток_склад_шт": "stock",
    "Комиссия_МП_проц": "commission_pct",
    "Логистика_итого_руб": "logistics_rub"
})

ozon = ozon.rename(columns={
    "report_date": "date",
    "ozon_sku": "article",
    "orders_cnt": "orders",
    "delivered_cnt": "delivered",
    "returned_cnt": "returned",
    "stock_balance": "stock",
    "market_benchmark_price": "benchmark_price"
})

# 3. Приводим даты и артикулы к единому виду
wb["date"] = pd.to_datetime(wb["date"], dayfirst=True)
ozon["date"] = pd.to_datetime(ozon["date"])

for df in [wb, ozon, products]:
    for col in ["article", "sku", "wb_id", "ozon_id"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.replace(" ", "")

# 4. Добавляем общий SKU и себестоимость
wb = wb.merge(
    products[["sku", "wb_id", "cost_price"]],
    left_on="article", right_on="wb_id", how="left"
)

ozon = ozon.merge(
    products[["sku", "ozon_id", "cost_price"]],
    left_on="article", right_on="ozon_id", how="left"
)

# 5. Переводим комиссию WB из процентов в рубли
wb["commission_rub"] = (
    wb["delivered"] * wb["seller_price"] * wb["commission_pct"] / 100
)

# 6. Добавляем название площадки и объединяем данные
wb["platform"] = "Wildberries"
ozon["platform"] = "Ozon"

# Убираем технические столбцы, которые отличаются у площадок
wb = wb.drop(columns=["wb_id", "commission_pct"])
ozon = ozon.drop(columns=["ozon_id"])

result = pd.concat([wb, ozon], ignore_index=True, sort=False)

# 7. Проверяем результат
print("Строк в исходных файлах:", len(wb) + len(ozon))
print("Строк после объединения:", len(result))
print("Несопоставленных товаров:", result["sku"].isna().sum())

assert len(result) == len(wb) + len(ozon), "Потеряны строки!"
assert result["sku"].notna().all(), "Есть несопоставленные артикулы!"

# 8. Сохраняем результат
result.to_csv("marketplace_result.csv", index=False, encoding="utf-8-sig")

print("Готово! Файл marketplace_result.csv создан.")
