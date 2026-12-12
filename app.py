import io
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ==============================================================================
# 1. НАСТРОЙКА СТРАНИЦЫ И ЧИСТЫЙ ДЕЛОВОЙ СТИЛЬ (БЕЗ ГРАДИЕНТОВ И ШУМА)
# ==============================================================================
st.set_page_config(
    page_title="Юнит-экономика маркетплейсов — ИП Волков А.С.",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
  /* Общий фон и типографика */
  .stApp {
    background-color: #F7F8FA;
    color: #111827;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
  }

  /* Убираем стандартную радужную полосу сверху и лишние отступы */
  header[data-testid="stHeader"] {
    background-color: #F7F8FA;
    border-bottom: 1px solid #E5E7EB;
  }
  .block-container {
    padding-top: 1.4rem;
    padding-bottom: 2.5rem;
    max-width: 1440px;
  }

  /* Сайдбар */
  section[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #E5E7EB;
  }
  section[data-testid="stSidebar"] .block-container {
    padding-top: 1.2rem;
  }

  /* Заголовок страницы */
  .page-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    padding-bottom: 14px;
    margin-bottom: 18px;
    border-bottom: 1px solid #E5E7EB;
  }
  .page-title {
    font-size: 22px;
    font-weight: 700;
    color: #111827;
    margin: 0;
    letter-spacing: -0.02em;
  }
  .page-subtitle {
    font-size: 13px;
    color: #6B7280;
    margin: 4px 0 0 0;
  }
  .etl-pill {
    display: inline-block;
    padding: 5px 11px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 500;
    background-color: #ECFDF5;
    color: #065F46;
    border: 1px solid #A7F3D0;
  }
  .etl-pill-warn {
    background-color: #FFFBEB;
    color: #92400E;
    border: 1px solid #FDE68A;
  }

  /* Карточки KPI */
  .kpi-card {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 14px 16px;
    height: 100%;
  }
  .kpi-card-ok { border-top: 3px solid #059669; }
  .kpi-card-warn { border-top: 3px solid #D97706; }
  .kpi-card-bad { border-top: 3px solid #DC2626; }
  .kpi-card-neutral { border-top: 3px solid #1D4ED8; }

  .kpi-label {
    font-size: 12px;
    font-weight: 600;
    color: #6B7280;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    margin-bottom: 6px;
  }
  .kpi-value {
    font-size: 24px;
    font-weight: 700;
    color: #111827;
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
  }
  .kpi-sub {
    font-size: 12px;
    color: #6B7280;
    margin-top: 6px;
  }

  /* Заголовки секций */
  .section-title {
    font-size: 15px;
    font-weight: 600;
    color: #111827;
    margin: 22px 0 10px 0;
  }
  .section-note {
    font-size: 12px;
    color: #6B7280;
    margin: -6px 0 12px 0;
  }

  /* Вкладки и таблицы */
  div[data-testid="stDataFrame"] {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    overflow: hidden;
  }
  .stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    border-bottom: 1px solid #E5E7EB;
  }
  .stTabs [data-baseweb="tab"] {
    background-color: transparent;
    border-radius: 6px 6px 0 0;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 500;
    color: #4B5563;
  }
  .stTabs [aria-selected="true"] {
    color: #1D4ED8 !important;
    font-weight: 600;
  }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ==============================================================================
# 2. ПОИСК И ЗАГРУЗКА ФАЙЛОВ (АВТОМАТИЧЕСКИ ПО РЕПОЗИТОРИЮ ИЛИ ЗАГРУЗКА В UI)
# ==============================================================================
def find_file(keyword: str, suffix: str) -> Optional[Path]:
    """Ищет нужный файл в корне, task/, data/ и frontend/src/data/."""
    base_dir = Path(__file__).resolve().parent
    search_dirs = [
        base_dir,
        base_dir / "data",
        base_dir / "task",
        base_dir.parent / "task",
        base_dir.parent / "data",
        base_dir / "frontend" / "src" / "data",
        base_dir.parent / "frontend" / "src" / "data",
    ]
    for folder in search_dirs:
        if not folder.exists():
            continue
        for file_path in folder.iterdir():
            if (
                file_path.is_file()
                and file_path.suffix.lower() == suffix
                and keyword.lower() in file_path.name.lower()
            ):
                return file_path
    return None


# ==============================================================================
# 3. ETL-ПАЙПЛАЙН: ОЧИСТКА, НОРМАЛИЗАЦИЯ, СОПОСТАВЛЕНИЕ SKU
# ==============================================================================
def run_etl(
    wb_df_raw: pd.DataFrame,
    oz_df_raw: pd.DataFrame,
    catalog: Dict,
) -> Tuple[pd.DataFrame, Dict]:
    """Объединяет несовместимые выгрузки WB и Ozon в единую витрину."""
    products = catalog.get("products", [])
    prod_df = pd.DataFrame(products)
    wb_map = prod_df.set_index("wb_id")[["sku", "title", "category", "cost_price", "base_price"]].to_dict("index")
    oz_map = prod_df.set_index("ozon_id")[["sku", "title", "category", "cost_price", "base_price"]].to_dict("index")

    # --- Wildberries ---
    wb = wb_df_raw.copy()
    wb.columns = [c.strip().lstrip("\ufeff") for c in wb.columns]
    raw_wb_art = wb["Артикул_WB"].astype(str)
    clean_wb_art = raw_wb_art.str.strip()
    trimmed_spaces = int((raw_wb_art != clean_wb_art).sum())

    wb["article"] = clean_wb_art
    wb["sku"] = wb["article"].map(lambda x: wb_map[x]["sku"] if x in wb_map else None)
    wb["title"] = wb["article"].map(lambda x: wb_map[x]["title"] if x in wb_map else None).fillna(wb["Наименование"])
    wb["category"] = wb["article"].map(lambda x: wb_map[x]["category"] if x in wb_map else "Без категории")
    wb["cost_price"] = wb["article"].map(lambda x: float(wb_map[x]["cost_price"]) if x in wb_map else 0.0)
    wb["date"] = pd.to_datetime(wb["Дата"].astype(str).str.strip(), format="%d.%m.%Y")
    wb["marketplace"] = "Wildberries"

    wb["seller_price"] = pd.to_numeric(wb["Цена_со_скидкой_руб"], errors="coerce").fillna(0.0)
    wb["competitor_price"] = pd.to_numeric(wb["Цена_конкурента_руб"], errors="coerce").fillna(0.0)
    wb["orders"] = pd.to_numeric(wb["Заказано_шт"], errors="coerce").fillna(0).astype(int)
    wb["buyouts"] = pd.to_numeric(wb["Выкуплено_шт"], errors="coerce").fillna(0).astype(int)
    wb["returns"] = pd.to_numeric(wb["Возвраты_шт"], errors="coerce").fillna(0).astype(int)
    wb["stock"] = pd.to_numeric(wb["Остаток_склад_шт"], errors="coerce").fillna(0).astype(int)
    wb["commission_pct"] = pd.to_numeric(wb["Комиссия_МП_проц"], errors="coerce").fillna(0.0)
    wb["logistics_rub"] = pd.to_numeric(wb["Логистика_итого_руб"], errors="coerce").fillna(0.0)

    # Перевод комиссии WB из процентов в рубли от выручки
    wb["revenue"] = wb["buyouts"] * wb["seller_price"]
    wb["commission_rub"] = (wb["revenue"] * wb["commission_pct"] / 100.0).round(2)

    # --- Ozon ---
    oz = oz_df_raw.copy()
    oz.columns = [c.strip().lstrip("\ufeff") for c in oz.columns]
    raw_oz_art = oz["ozon_sku"].astype(str)
    clean_oz_art = raw_oz_art.str.strip()
    trimmed_spaces += int((raw_oz_art != clean_oz_art).sum())

    oz["article"] = clean_oz_art
    oz["sku"] = oz["article"].map(lambda x: oz_map[x]["sku"] if x in oz_map else None)
    oz["title"] = oz["article"].map(lambda x: oz_map[x]["title"] if x in oz_map else None).fillna(oz["product_name"])
    oz["category"] = oz["article"].map(lambda x: oz_map[x]["category"] if x in oz_map else "Без категории")
    oz["cost_price"] = oz["article"].map(lambda x: float(oz_map[x]["cost_price"]) if x in oz_map else 0.0)
    oz["date"] = pd.to_datetime(oz["report_date"].astype(str).str.strip(), format="%Y-%m-%d")
    oz["marketplace"] = "Ozon"

    oz["seller_price"] = pd.to_numeric(oz["seller_price"], errors="coerce").fillna(0.0)
    oz["competitor_price"] = pd.to_numeric(oz["market_benchmark_price"], errors="coerce").fillna(0.0)
    oz["orders"] = pd.to_numeric(oz["orders_cnt"], errors="coerce").fillna(0).astype(int)
    oz["buyouts"] = pd.to_numeric(oz["delivered_cnt"], errors="coerce").fillna(0).astype(int)
    oz["returns"] = pd.to_numeric(oz["returned_cnt"], errors="coerce").fillna(0).astype(int)
    oz["stock"] = pd.to_numeric(oz["stock_balance"], errors="coerce").fillna(0).astype(int)
    oz["commission_rub"] = pd.to_numeric(oz["commission_rub"], errors="coerce").fillna(0.0)
    oz["logistics_rub"] = pd.to_numeric(oz["logistics_rub"], errors="coerce").fillna(0.0)
    oz["revenue"] = oz["buyouts"] * oz["seller_price"]

    cols = [
        "date", "marketplace", "sku", "article", "title", "category",
        "cost_price", "seller_price", "competitor_price",
        "orders", "buyouts", "returns", "stock",
        "revenue", "commission_rub", "logistics_rub",
    ]

    unmatched_wb = wb[wb["sku"].isna()]["article"].unique().tolist()
    unmatched_oz = oz[oz["sku"].isna()]["article"].unique().tolist()

    unified = pd.concat([wb[cols], oz[cols]], ignore_index=True)
    unified = unified.dropna(subset=["sku"]).sort_values(["marketplace", "sku", "date"]).reset_index(drop=True)

    # Расчёт всех 5 метрик юнит-экономики строго по формулам ТЗ
    unified["total_profit"] = np.where(
        unified["buyouts"] > 0,
        unified["revenue"] - unified["commission_rub"] - unified["logistics_rub"] - unified["buyouts"] * unified["cost_price"],
        0.0,
    )
    unified["unit_profit"] = np.where(
        unified["buyouts"] > 0,
        unified["total_profit"] / unified["buyouts"],
        0.0,
    )
    unified["buyout_rate"] = np.where(
        unified["orders"] > 0,
        (unified["buyouts"] / unified["orders"]) * 100.0,
        0.0,
    )
    unified["return_rate"] = np.where(
        unified["orders"] > 0,
        (unified["returns"] / unified["orders"]) * 100.0,
        0.0,
    )
    unified["price_index"] = np.where(
        unified["competitor_price"] > 0,
        unified["seller_price"] / unified["competitor_price"],
        1.0,
    )

    # Оборачиваемость: запас в днях по среднесуточным выкупам за 7 дней
    unified["avg_buyouts_7d"] = unified.groupby(["marketplace", "sku"])["buyouts"].transform(
        lambda s: s.rolling(7, min_periods=1).mean()
    )
    unified["stock_days"] = np.where(
        unified["stock"] <= 0,
        0.0,
        np.where(unified["avg_buyouts_7d"] > 0, unified["stock"] / unified["avg_buyouts_7d"], 99.0),
    )

    # Базовый уровень заказов за предыдущие 7 дней для детекции падения продаж
    unified["prev_orders_7d"] = unified.groupby(["marketplace", "sku"])["orders"].transform(
        lambda s: s.shift(1).rolling(7, min_periods=3).mean()
    )
    unified["sales_drop_pct"] = np.where(
        unified["prev_orders_7d"].notna() & (unified["prev_orders_7d"] > 0),
        (1.0 - unified["orders"] / unified["prev_orders_7d"]) * 100.0,
        0.0,
    )

    total_in = len(wb_df_raw) + len(oz_df_raw)
    total_out = len(unified)
    etl_report = {
        "wb_rows": len(wb_df_raw),
        "oz_rows": len(oz_df_raw),
        "total_in": total_in,
        "total_out": total_out,
        "lost_rows": total_in - total_out,
        "trimmed_spaces": trimmed_spaces,
        "unmatched": unmatched_wb + unmatched_oz,
        "ok": (total_in == total_out) and (len(unmatched_wb) + len(unmatched_oz) == 0),
    }
    return unified, etl_report


# ==============================================================================
# 4. ДЕТЕКТОР АНОМАЛИЙ И СВОДКИ
# ==============================================================================
def detect_anomalies(df: pd.DataFrame, th: Dict[str, float]) -> pd.DataFrame:
    """Формирует таблицу сработавших аномалий с датой, площадкой, SKU, причиной и значением."""
    records: List[Dict] = []

    for r in df.itertuples(index=False):
        date_str = r.date.strftime("%Y-%m-%d")

        # 1. Выход индекса цен за коридор
        if r.price_index > th["price_index_max"]:
            records.append({
                "Дата": date_str,
                "Площадка": r.marketplace,
                "SKU": r.sku,
                "Товар": r.title,
                "Критичность": "Критическая" if r.price_index >= th["price_index_max"] + 0.1 else "Предупреждение",
                "Тип": "Индекс цен",
                "Причина срабатывания": "Цена выше рыночного коридора",
                "Значение": f"{r.price_index:.2f}",
                "Порог": f"<= {th['price_index_max']:.2f}",
                "Детали": f"Наша цена {r.seller_price:,.0f} ₽ vs рынок {r.competitor_price:,.0f} ₽",
            })
        elif r.price_index < th["price_index_min"]:
            records.append({
                "Дата": date_str,
                "Площадка": r.marketplace,
                "SKU": r.sku,
                "Товар": r.title,
                "Критичность": "Предупреждение",
                "Тип": "Индекс цен",
                "Причина срабатывания": "Цена ниже рыночного коридора",
                "Значение": f"{r.price_index:.2f}",
                "Порог": f">= {th['price_index_min']:.2f}",
                "Детали": f"Наша цена {r.seller_price:,.0f} ₽ vs рынок {r.competitor_price:,.0f} ₽",
            })

        # 2. Падение заказов относительно 7-дневной базы
        if pd.notna(r.prev_orders_7d) and r.prev_orders_7d >= 6 and r.sales_drop_pct >= th["sales_drop_pct"]:
            records.append({
                "Дата": date_str,
                "Площадка": r.marketplace,
                "SKU": r.sku,
                "Товар": r.title,
                "Критичность": "Критическая" if r.sales_drop_pct >= 60 else "Предупреждение",
                "Тип": "Падение заказов",
                "Причина срабатывания": "Резкое падение заказов к 7-дн. базе",
                "Значение": f"-{r.sales_drop_pct:.1f}%",
                "Порог": f"-{th['sales_drop_pct']:.0f}%",
                "Детали": f"Заказов: {r.orders} шт (среднее 7 дн: {r.prev_orders_7d:.1f} шт)",
            })

        # 3. Всплеск возвратов
        if r.orders >= 5 and r.return_rate >= th["max_return_rate_pct"]:
            records.append({
                "Дата": date_str,
                "Площадка": r.marketplace,
                "SKU": r.sku,
                "Товар": r.title,
                "Критичность": "Критическая" if r.return_rate >= 25 else "Предупреждение",
                "Тип": "Возвраты",
                "Причина срабатывания": "Превышен порог доли возвратов",
                "Значение": f"{r.return_rate:.1f}%",
                "Порог": f"<= {th['max_return_rate_pct']:.0f}%",
                "Детали": f"Возвратов: {r.returns} из {r.orders} заказов (выкуп {r.buyout_rate:.1f}%)",
            })

        # 4. Обнуление или низкий остаток
        if r.stock <= 0:
            records.append({
                "Дата": date_str,
                "Площадка": r.marketplace,
                "SKU": r.sku,
                "Товар": r.title,
                "Критичность": "Критическая",
                "Тип": "Остатки",
                "Причина срабатывания": "Обнуление остатков (Out-of-Stock)",
                "Значение": "0 шт (0 дн)",
                "Порог": f">= {th['min_stock_days']} дн",
                "Детали": "Товар закончился на складе, продажи остановлены",
            })
        elif r.stock_days < th["min_stock_days"]:
            records.append({
                "Дата": date_str,
                "Площадка": r.marketplace,
                "SKU": r.sku,
                "Товар": r.title,
                "Критичность": "Критическая" if r.stock_days <= 2 else "Предупреждение",
                "Тип": "Остатки",
                "Причина срабатывания": "Низкий запас на складе",
                "Значение": f"{r.stock_days:.1f} дн",
                "Порог": f">= {th['min_stock_days']} дн",
                "Детали": f"Остаток: {r.stock} шт (выкупы 7д: {r.avg_buyouts_7d:.1f} шт/дн)",
            })

    if not records:
        return pd.DataFrame(
            columns=["Дата", "Площадка", "SKU", "Товар", "Критичность", "Тип", "Причина срабатывания", "Значение", "Порог", "Детали"]
        )

    res = pd.DataFrame(records)
    sev_order = {"Критическая": 0, "Предупреждение": 1}
    res["_sev"] = res["Критичность"].map(sev_order)
    res = res.sort_values(["Дата", "_sev", "SKU"], ascending=[False, True, True]).drop(columns=["_sev"]).reset_index(drop=True)
    return res


def build_sku_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Агрегированная таблица по SKU и площадке."""
    if df.empty:
        return pd.DataFrame()

    latest = df.sort_values("date").groupby(["sku", "marketplace"], as_index=False).last()
    latest_map = latest.set_index(["sku", "marketplace"])[["stock", "stock_days"]]

    agg = df.groupby(["sku", "marketplace", "title", "category"], as_index=False).agg(
        Заказано=("orders", "sum"),
        Выкуплено=("buyouts", "sum"),
        Возвраты=("returns", "sum"),
        Выручка=("revenue", "sum"),
        Прибыль_итого=("total_profit", "sum"),
        Индекс_цен=("price_index", "mean"),
    )

    agg["Прибыль на выкуп, ₽"] = np.where(agg["Выкуплено"] > 0, agg["Прибыль_итого"] / agg["Выкуплено"], 0.0).round(0)
    agg["Доля выкупа, %"] = np.where(agg["Заказано"] > 0, agg["Выкуплено"] / agg["Заказано"] * 100.0, 0.0).round(1)
    agg["Возвраты, %"] = np.where(agg["Заказано"] > 0, agg["Возвраты"] / agg["Заказано"] * 100.0, 0.0).round(1)
    agg["Выручка, ₽"] = agg["Выручка"].round(0)
    agg["Индекс цен"] = agg["Индекс_цен"].round(2)

    agg = agg.set_index(["sku", "marketplace"]).join(latest_map).reset_index()
    agg["Остаток, шт"] = agg["stock"].astype(int)
    agg["Запас, дн"] = agg["stock_days"].round(1)

    return agg[[
        "sku", "marketplace", "title", "Выручка, ₽", "Прибыль на выкуп, ₽",
        "Доля выкупа, %", "Возвраты, %", "Остаток, шт", "Запас, дн", "Индекс цен"
    ]].rename(columns={"sku": "SKU", "marketplace": "Площадка", "title": "Товар"}).sort_values("Выручка, ₽", ascending=False)


def build_excel_bytes(
    sku_summary: pd.DataFrame,
    anomalies_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
) -> bytes:
    """Генерирует .xlsx с 3 листами строго по текущим фильтрам дашборда."""
    buffer = io.BytesIO()
    daily_export = filtered_df[[
        "date", "marketplace", "sku", "article", "title",
        "seller_price", "competitor_price", "price_index",
        "orders", "buyouts", "returns", "revenue",
        "commission_rub", "logistics_rub", "cost_price",
        "unit_profit", "buyout_rate", "stock", "stock_days"
    ]].copy()
    daily_export["date"] = daily_export["date"].dt.strftime("%Y-%m-%d")
    daily_export.columns = [
        "Дата", "Площадка", "SKU", "Артикул", "Товар",
        "Цена продажи, ₽", "Цена конкурента, ₽", "Индекс цен",
        "Заказы, шт", "Выкупы, шт", "Возвраты, шт", "Выручка, ₽",
        "Комиссия, ₽", "Логистика, ₽", "Себестоимость, ₽",
        "Прибыль на выкуп, ₽", "Доля выкупа, %", "Остаток, шт", "Запас, дн"
    ]

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        sku_summary.to_excel(writer, sheet_name="Сводка по SKU", index=False)
        (anomalies_df if not anomalies_df.empty else pd.DataFrame([{"Статус": "Аномалий не обнаружено"}])).to_excel(
            writer, sheet_name="Аномалии", index=False
        )
        daily_export.to_excel(writer, sheet_name="Детализация по дням", index=False)

        # Автоподбор ширины колонок
        for sheet_name in writer.sheets:
            ws = writer.sheets[sheet_name]
            for col in ws.columns:
                max_len = max(len(str(cell.value or "")) for cell in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 42)

    return buffer.getvalue()


# ==============================================================================
# 5. ОСНОВНОЙ ИНТЕРФЕЙС STREAMLIT
# ==============================================================================
def fmt_rub(value: float) -> str:
    return f"{value:,.0f} ₽".replace(",", " ")


def render_kpi(col, label: str, value: str, sub: str, tone: str = "neutral"):
    col.markdown(
        f"""
        <div class="kpi-card kpi-card-{tone}">
          <div class="kpi-label">{label}</div>
          <div class="kpi-value">{value}</div>
          <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main():
    # --- Загрузка данных ---
    wb_path = find_file("wb_sales_export", ".csv")
    oz_path = find_file("ozon_sales_export", ".csv")
    cat_path = find_file("catalog_and_thresholds", ".json")

    with st.sidebar:
        st.markdown("### Фильтры и параметры")

        with st.expander("Загрузить свои файлы (опционально)", expanded=False):
            up_wb = st.file_uploader("Wildberries CSV (;)", type=["csv"], key="up_wb")
            up_oz = st.file_uploader("Ozon CSV (,)", type=["csv"], key="up_oz")
            up_cat = st.file_uploader("Справочник SKU (JSON)", type=["json"], key="up_cat")

    if up_wb is not None:
        wb_raw = pd.read_csv(up_wb, sep=";", encoding="utf-8-sig")
    elif wb_path is not None:
        wb_raw = pd.read_csv(wb_path, sep=";", encoding="utf-8-sig")
    else:
        st.error("Не найден файл wb_sales_export.csv. Положите его в папку с проектом или загрузите в сайдбаре.")
        st.stop()

    if up_oz is not None:
        oz_raw = pd.read_csv(up_oz, sep=",", encoding="utf-8-sig")
    elif oz_path is not None:
        oz_raw = pd.read_csv(oz_path, sep=",", encoding="utf-8-sig")
    else:
        st.error("Не найден файл ozon_sales_export.csv. Положите его в папку с проектом или загрузите в сайдбаре.")
        st.stop()

    if up_cat is not None:
        catalog = json.load(up_cat)
    elif cat_path is not None:
        with open(cat_path, "r", encoding="utf-8") as f:
            catalog = json.load(f)
    else:
        st.error("Не найден файл catalog_and_thresholds.json. Положите его в папку с проектом или загрузите в сайдбаре.")
        st.stop()

    df_all, etl_report = run_etl(wb_raw, oz_raw, catalog)
    default_th = catalog.get("default_thresholds", {
        "sales_drop_pct": 35.0,
        "max_return_rate_pct": 18.0,
        "price_index_min": 0.90,
        "price_index_max": 1.12,
        "min_stock_days": 7,
    })

    min_date = df_all["date"].min().date()
    max_date = df_all["date"].max().date()
    all_skus = sorted(df_all["sku"].unique().tolist())

    # --- Боковая панель фильтров ---
    with st.sidebar:
        preset = st.selectbox(
            "Быстрый переход к контрольному кейсу",
            [
                "Весь каталог (общий обзор)",
                "WB SKU-105 — Ценовая война и обвал продаж",
                "WB SKU-106 — Всплеск возвратов (>30%)",
                "WB SKU-104 — Дефицит остатков (Out-of-Stock)",
                "Ozon SKU-102 — Завышенная цена (+18%)",
            ],
        )

        # Определяем значения фильтров из пресета
        preset_mp = ["Wildberries", "Ozon"]
        preset_skus = all_skus
        preset_dates = (min_date, max_date)

        if "SKU-105" in preset:
            preset_mp, preset_skus = ["Wildberries"], ["SKU-105"]
            preset_dates = (pd.Timestamp("2026-12-01").date(), max_date)
        elif "SKU-106" in preset:
            preset_mp, preset_skus = ["Wildberries"], ["SKU-106"]
            preset_dates = (pd.Timestamp("2026-11-28").date(), max_date)
        elif "SKU-104" in preset:
            preset_mp, preset_skus = ["Wildberries"], ["SKU-104"]
            preset_dates = (pd.Timestamp("2026-11-29").date(), max_date)
        elif "SKU-102" in preset:
            preset_mp, preset_skus = ["Ozon"], ["SKU-102"]
            preset_dates = (pd.Timestamp("2026-12-01").date(), max_date)

        date_range = st.date_input(
            "Период анализа",
            value=preset_dates,
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(date_range, tuple) and len(date_range) == 2:
            start_d, end_d = date_range
        else:
            start_d = end_d = date_range[0] if isinstance(date_range, tuple) else date_range

        selected_mp = st.multiselect(
            "Площадки",
            options=["Wildberries", "Ozon"],
            default=preset_mp,
        )
        selected_skus = st.multiselect(
            "Товары (SKU)",
            options=all_skus,
            default=preset_skus,
        )

        st.markdown("---")
        st.markdown("#### Пороги аномалий")
        th_sales_drop = st.slider("Падение заказов, %", 10, 80, int(default_th["sales_drop_pct"]), 5)
        th_return_rate = st.slider("Макс. доля возвратов, %", 5, 45, int(default_th["max_return_rate_pct"]), 1)
        c1, c2 = st.columns(2)
        th_pi_min = c1.number_input("Индекс цен мин.", 0.50, 1.00, float(default_th["price_index_min"]), 0.02)
        th_pi_max = c2.number_input("Индекс цен макс.", 1.00, 2.00, float(default_th["price_index_max"]), 0.02)
        th_stock_days = st.slider("Мин. запас, дней", 1, 21, int(default_th["min_stock_days"]), 1)

    thresholds = {
        "sales_drop_pct": float(th_sales_drop),
        "max_return_rate_pct": float(th_return_rate),
        "price_index_min": float(th_pi_min),
        "price_index_max": float(th_pi_max),
        "min_stock_days": int(th_stock_days),
    }

    # --- Применение фильтров ---
    mask = (
        (df_all["date"].dt.date >= start_d)
        & (df_all["date"].dt.date <= end_d)
        & (df_all["marketplace"].isin(selected_mp))
        & (df_all["sku"].isin(selected_skus))
    )
    df = df_all.loc[mask].copy()

    # --- Шапка ---
    etl_cls = "etl-pill" if etl_report["ok"] else "etl-pill etl-pill-warn"
    etl_text = (
        f"ETL: {etl_report['total_out']}/{etl_report['total_in']} строк • "
        f"пробелов очищено: {etl_report['trimmed_spaces']} • потерь: {etl_report['lost_rows']}"
    )
    st.markdown(
        f"""
        <div class="page-header">
          <div>
            <h1 class="page-title">Бизнес-аналитика и юнит-экономика маркетплейсов</h1>
            <p class="page-subtitle">{catalog.get("seller_name", "Селлер")} • Период: {start_d.strftime("%d.%m.%Y")} — {end_d.strftime("%d.%m.%Y")}</p>
          </div>
          <div class="{etl_cls}">{etl_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if df.empty:
        st.warning("По выбранным фильтрам нет данных. Выберите хотя бы одну площадку и один SKU в боковой панели.")
        st.stop()

    sku_summary = build_sku_summary(df)
    anomalies_df = detect_anomalies(df, thresholds)

    # --- Кнопка экспорта в Excel в сайдбаре (с учётом текущих фильтров) ---
    excel_bytes = build_excel_bytes(sku_summary, anomalies_df, df)
    with st.sidebar:
        st.markdown("---")
        st.download_button(
            label="Скачать отчёт Excel (.xlsx)",
            data=excel_bytes,
            file_name=f"analytics_report_{start_d}_{end_d}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            type="primary",
        )

    # --- Блок 1: 5 KPI-карточек ---
    total_rev = float(df["revenue"].sum())
    total_orders = int(df["orders"].sum())
    total_buyouts = int(df["buyouts"].sum())
    total_returns = int(df["returns"].sum())
    avg_unit_profit = float(df["total_profit"].sum() / total_buyouts) if total_buyouts > 0 else 0.0
    buyout_rate = (total_buyouts / total_orders * 100.0) if total_orders > 0 else 0.0
    return_rate = (total_returns / total_orders * 100.0) if total_orders > 0 else 0.0
    avg_price_idx = float(df["price_index"].mean())

    latest_pairs = df.sort_values("date").groupby(["marketplace", "sku"], as_index=False).last()
    avg_stock_days = float(latest_pairs["stock_days"].mean()) if not latest_pairs.empty else 0.0
    oos_count = int((latest_pairs["stock"] <= 0).sum())

    k1, k2, k3, k4, k5 = st.columns(5)
    render_kpi(k1, "Выручка", fmt_rub(total_rev), f"Выкупов: {total_buyouts:,} из {total_orders:,} шт".replace(",", " "), "neutral")
    render_kpi(k2, "Прибыль / 1 выкуп", fmt_rub(avg_unit_profit), "Чистая маржа на единицу", "ok" if avg_unit_profit >= 250 else "warn")
    render_kpi(k3, "Доля выкупа", f"{buyout_rate:.1f}%", f"Возвраты: {return_rate:.1f}% ({total_returns} шт)", "bad" if return_rate >= thresholds["max_return_rate_pct"] else "ok")
    render_kpi(
        k4,
        "Запас на складе",
        f"{avg_stock_days:.1f} дн",
        f"Нулевой остаток: {oos_count} поз." if oos_count > 0 else f"Порог: >= {thresholds['min_stock_days']} дн",
        "bad" if oos_count > 0 else ("warn" if avg_stock_days < thresholds["min_stock_days"] else "ok"),
    )
    render_kpi(
        k5,
        "Индекс цен",
        f"{avg_price_idx:.2f}",
        f"Коридор: {thresholds['price_index_min']:.2f} — {thresholds['price_index_max']:.2f}",
        "bad" if (avg_price_idx > thresholds["price_index_max"] or avg_price_idx < thresholds["price_index_min"]) else "ok",
    )

    # --- Блок 2: Графики динамики ---
    st.markdown('<div class="section-title">Динамика ключевых показателей</div>', unsafe_allow_html=True)
    daily = df.groupby("date", as_index=False).agg(
        orders=("orders", "sum"),
        buyouts=("buyouts", "sum"),
        returns=("returns", "sum"),
        stock=("stock", "sum"),
        price_index=("price_index", "mean"),
    )
    daily["buyout_rate"] = np.where(daily["orders"] > 0, daily["buyouts"] / daily["orders"] * 100.0, 0.0)
    daily["return_rate"] = np.where(daily["orders"] > 0, daily["returns"] / daily["orders"] * 100.0, 0.0)

    rev_mp = df.pivot_table(index="date", columns="marketplace", values="revenue", aggfunc="sum", fill_value=0.0).reset_index()

    tab_rev, tab_ord, tab_price, tab_ret, tab_stock = st.tabs([
        "Выручка по площадкам", "Заказы и выкупы", "Индекс цен", "Выкуп и возвраты (%)", "Остатки на складе"
    ])

    base_layout = dict(
        template="plotly_white",
        height=320,
        margin=dict(l=12, r=12, t=24, b=12),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#374151", size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
    )

    with tab_rev:
        fig = go.Figure()
        if "Wildberries" in rev_mp.columns:
            fig.add_trace(go.Scatter(x=rev_mp["date"], y=rev_mp["Wildberries"], name="Wildberries", mode="lines+markers", line=dict(color="#7E22CE", width=2.2)))
        if "Ozon" in rev_mp.columns:
            fig.add_trace(go.Scatter(x=rev_mp["date"], y=rev_mp["Ozon"], name="Ozon", mode="lines+markers", line=dict(color="#1D4ED8", width=2.2)))
        fig.update_layout(**base_layout, yaxis_title="Выручка, ₽")
        st.plotly_chart(fig, use_container_width=True)

    with tab_ord:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=daily["date"], y=daily["orders"], name="Заказано", marker_color="#93C5FD"))
        fig.add_trace(go.Bar(x=daily["date"], y=daily["buyouts"], name="Выкуплено", marker_color="#1D4ED8"))
        fig.add_trace(go.Bar(x=daily["date"], y=daily["returns"], name="Возвраты", marker_color="#DC2626"))
        fig.update_layout(**base_layout, barmode="group", yaxis_title="Штук")
        st.plotly_chart(fig, use_container_width=True)

    with tab_price:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=daily["date"], y=daily["price_index"], name="Индекс цен", mode="lines+markers", line=dict(color="#1D4ED8", width=2.4)))
        fig.add_hline(y=thresholds["price_index_max"], line_dash="dash", line_color="#DC2626", annotation_text=f"Макс {thresholds['price_index_max']:.2f}")
        fig.add_hline(y=thresholds["price_index_min"], line_dash="dash", line_color="#D97706", annotation_text=f"Мин {thresholds['price_index_min']:.2f}")
        fig.update_layout(**base_layout, yaxis_title="Индекс цен")
        st.plotly_chart(fig, use_container_width=True)

    with tab_ret:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=daily["date"], y=daily["buyout_rate"], name="Доля выкупа, %", mode="lines+markers", line=dict(color="#059669", width=2.2)))
        fig.add_trace(go.Scatter(x=daily["date"], y=daily["return_rate"], name="Доля возвратов, %", mode="lines+markers", line=dict(color="#DC2626", width=2.2)))
        fig.add_hline(y=thresholds["max_return_rate_pct"], line_dash="dash", line_color="#DC2626", annotation_text=f"Порог возвратов {thresholds['max_return_rate_pct']:.0f}%")
        fig.update_layout(**base_layout, yaxis_title="Проценты, %")
        st.plotly_chart(fig, use_container_width=True)

    with tab_stock:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=daily["date"], y=daily["stock"], name="Остаток, шт", fill="tozeroy", line=dict(color="#0284C7", width=2.2), fillcolor="rgba(2,132,199,0.10)"))
        fig.update_layout(**base_layout, yaxis_title="Остаток, шт")
        st.plotly_chart(fig, use_container_width=True)

    # --- Блок 3: Таблица аномалий ---
    crit_cnt = int((anomalies_df["Критичность"] == "Критическая").sum()) if not anomalies_df.empty else 0
    st.markdown(
        f'<div class="section-title">Журнал аномалий — найдено {len(anomalies_df)} (критических: {crit_cnt})</div>',
        unsafe_allow_html=True,
    )

    f1, f2 = st.columns([2, 2])
    anom_type = f1.selectbox("Фильтр по типу аномалии", ["Все типы", "Индекс цен", "Падение заказов", "Возвраты", "Остатки"])
    anom_sev = f2.radio("Критичность", ["Все", "Критическая", "Предупреждение"], horizontal=True)

    view_anom = anomalies_df.copy()
    if anom_type != "Все типы":
        view_anom = view_anom[view_anom["Тип"] == anom_type]
    if anom_sev != "Все":
        view_anom = view_anom[view_anom["Критичность"] == anom_sev]

    if view_anom.empty:
        st.info("По заданным условиям и порогам аномалий не обнаружено.")
    else:
        st.dataframe(
            view_anom[["Дата", "Площадка", "SKU", "Критичность", "Причина срабатывания", "Значение", "Порог", "Детали"]],
            use_container_width=True,
            hide_index=True,
            height=300,
        )

    # --- Блок 4: Сводная таблица по SKU ---
    st.markdown('<div class="section-title">Сводка юнит-экономики по SKU</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-note">Все показатели пересчитаны строго за выбранный период и совпадают с листом «Сводка по SKU» в Excel.</div>',
        unsafe_allow_html=True,
    )
    st.dataframe(
        sku_summary,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Выручка, ₽": st.column_config.NumberColumn(format="%.0f ₽"),
            "Прибыль на выкуп, ₽": st.column_config.NumberColumn(format="%.0f ₽"),
            "Доля выкупа, %": st.column_config.NumberColumn(format="%.1f %%"),
            "Возвраты, %": st.column_config.NumberColumn(format="%.1f %%"),
            "Запас, дн": st.column_config.NumberColumn(format="%.1f дн"),
            "Индекс цен": st.column_config.NumberColumn(format="%.2f"),
        },
    )


if __name__ == "__main__":
    main()
