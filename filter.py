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
