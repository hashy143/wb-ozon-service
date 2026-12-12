"""Локальный дашборд продаж и остатков WB и Ozon."""

import csv
from datetime import date
from io import BytesIO
from math import isfinite

import pandas as pd
import streamlit as st

from analyst1 import KEY_FIELDS, Thresholds, analyze_sales
from analyst_2 import calculate_metrics
from filter import marketplace_csv, normalize_sources, read_sources


KEYS = list(KEY_FIELDS)
DEMO_CASES = {
    "WB SKU-105 · Цена и падение заказов": ("WB", "SKU-105", date(2026, 12, 5)),
    "Ozon SKU-102 · Завышенная цена": ("Ozon", "SKU-102", date(2026, 12, 4)),
    "WB SKU-106 · Всплеск возвратов": ("WB", "SKU-106", date(2026, 11, 30)),
    "WB SKU-104 · Нулевой остаток": ("WB", "SKU-104", date(2026, 12, 4)),
}
PLATFORMS = {"WB": "Wildberries", "Ozon": "Ozon"}
THRESHOLD_CONTROLS = {
    "sales_drop_pct": ("Падение заказов, %", 0.1, 100.0, 1.0),
    "max_return_rate_pct": ("Максимальная доля возвратов, %", 0.0, 100.0, 1.0),
    "price_index_min": ("Индекс цен от", 0.01, None, 0.01),
    "price_index_max": ("Индекс цен до", 0.01, None, 0.01),
    "min_stock_days": ("Минимальный запас, дней", 0.0, None, 1.0),
}
RULES = {
    "price_index_low": "Индекс цен ниже коридора",
    "price_index_high": "Индекс цен выше коридора",
    "orders_drop": "Падение заказов",
    "high_return_rate": "Высокая доля возвратов",
    "low_stock": "Низкий запас",
    "out_of_stock": "Нулевой остаток",
}
LABELS = {
    "date": "Дата", "marketplace": "Площадка", "sku": "SKU", "article": "Артикул",
    "product_name": "Товар", "orders": "Заказы, шт.", "buyouts": "Выкупы, шт.",
    "returns": "Возвраты, шт.", "stock": "Остаток, шт.",
    "revenue_rub": "Выручка, ₽", "profit_per_buyout_rub": "Прибыль на выкуп, ₽",
    "price_index": "Индекс цен", "buyout_rate_pct": "Выкуп, %",
    "return_rate_pct": "Возвраты, %", "stock_days": "Запас, дней",
    "avg_daily_buyouts_7d": "Выкупы за 7 дней, шт./день",
    "rule": "Аномалия", "value": "Значение", "threshold": "Порог",
    "reference_value": "База сравнения", "severity": "Критичность",
}


@st.cache_data(show_spinner=False, max_entries=8)
def load_dataset(sources):
    rows, catalog, defaults = normalize_sources(*sources)
    thresholds = {}
    for field, (label, low, high, _) in THRESHOLD_CONTROLS.items():
        value = float(defaults[field])
        if not isfinite(value) or value < low or (high is not None and value > high):
            raise ValueError(f"Недопустимый порог в справочнике: {label}.")
        thresholds[field] = value
    Thresholds.from_catalog_defaults(thresholds)
    return rows, catalog, thresholds


def inventory_alerts(metrics, thresholds):
    alerts = []
    for row in metrics:
        key = {field: row[field] for field in KEYS}
        if not row["alerts"]:
            continue
        for rule in row["alerts"].split("|"):
            if rule == "high_return_rate":
                value, limit = row["return_rate_pct"], thresholds["max_return_rate_pct"]
            elif rule == "low_stock":
                value, limit = row["stock_days"], thresholds["min_stock_days"]
            else:
                value = limit = 0
            alerts.append({**key, "rule": rule, "value": value, "threshold": limit,
                           "reference_value": None})

    return alerts


@st.cache_data(show_spinner=False, max_entries=16)
def calculate_dashboard(rows, thresholds):
    sales, alerts = analyze_sales(rows, Thresholds.from_catalog_defaults(thresholds))
    inventory = calculate_metrics(rows, thresholds)
    alerts.extend(inventory_alerts(inventory, thresholds))

    products = pd.DataFrame(rows)[KEYS + ["article", "product_name"]]
    daily = (
        pd.DataFrame(sales)
        .merge(pd.DataFrame(inventory).drop(columns="alerts"), on=KEYS, validate="one_to_one")
        .merge(products, on=KEYS, validate="one_to_one")
        .sort_values(KEYS)
    )
    for field in ("profit_per_buyout_rub", "stock_days", "price_index", "avg_daily_buyouts_7d"):
        daily[field] = pd.to_numeric(daily[field])
    anomalies = pd.DataFrame(
        alerts, columns=KEYS + ["rule", "value", "threshold", "reference_value"],
    ).sort_values("date", ascending=False, kind="stable")
    rule, value = anomalies["rule"], anomalies["value"]
    critical = (
        rule.eq("out_of_stock")
        | (rule.eq("price_index_high") & value.ge(thresholds["price_index_max"] + 0.1))
        | (rule.eq("orders_drop") & value.ge(60))
        | (rule.eq("high_return_rate") & value.ge(25))
        | (rule.eq("low_stock") & value.le(2))
    )
    anomalies["severity"] = critical.map({True: "Критическая", False: "Предупреждение"})
    return daily, anomalies


def select_rows(frame, interval, marketplace, skus):
    start, end = interval
    selected = frame["date"].between(start.isoformat(), end.isoformat())
    if marketplace != "all":
        selected &= frame["marketplace"].eq(marketplace)
    if skus:
        selected &= frame["sku"].isin(skus)
    return frame.loc[selected].copy()


def ratio(numerator, denominator, scale=1):
    return numerator / denominator * scale if denominator else None


def summarize(daily, per_marketplace):
    snapshot = daily.groupby(["marketplace", "sku"], sort=False).tail(1)
    groups = ["sku", "marketplace"] if per_marketplace else ["sku"]
    quantities = daily.assign(profit=daily["profit_per_buyout_rub"].fillna(0) * daily["buyouts"])
    totals = quantities.groupby(groups, as_index=False).agg(
        product_name=("product_name", "first"),
        orders=("orders", "sum"), buyouts=("buyouts", "sum"), returns=("returns", "sum"),
        revenue_rub=("revenue_rub", "sum"), profit=("profit", "sum"),
        price_index=("price_index", "mean"),
    )
    if per_marketplace:
        stock = snapshot[groups + ["stock", "stock_days"]]
    else:
        stock = snapshot.groupby(groups, as_index=False).agg(
            stock=("stock", "sum"),
            daily_buyouts=("avg_daily_buyouts_7d", lambda values: values.sum(min_count=len(values))),
        )
        stock["stock_days"] = stock["stock"] / stock["daily_buyouts"].replace(0, float("nan"))
        stock.loc[stock["stock"].eq(0), "stock_days"] = 0.0
        stock = stock.drop(columns="daily_buyouts")
    totals["profit_per_buyout_rub"] = totals["profit"] / totals["buyouts"].replace(0, float("nan"))
    totals["buyout_rate_pct"] = totals["buyouts"] / totals["orders"].replace(0, float("nan")) * 100
    totals["return_rate_pct"] = totals["returns"] / totals["orders"].replace(0, float("nan")) * 100
    return totals.drop(columns="profit").merge(stock, on=groups).sort_values("revenue_rub", ascending=False)


def display_frame(frame):
    return frame.replace({"marketplace": PLATFORMS, "rule": RULES}).rename(columns=LABELS)


@st.cache_data(show_spinner=False, max_entries=16)
def excel_report(summary, daily, anomalies):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, table in (
            ("Сводка", summary), ("Данные по дням", daily), ("Аномалии", anomalies),
        ):
            if "Дата" in table:
                table = table.assign(Дата=pd.to_datetime(table["Дата"]).dt.date)
            table.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "C2"
            sheet.auto_filter.ref = sheet.dimensions
            for column in sheet.columns:
                width = max(len(str(cell.value or "")) for cell in column)
                sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 12), 44)
                for cell in column:
                    if cell.data_type == "f":
                        cell.data_type = "s"
                    elif isinstance(cell.value, float):
                        cell.number_format = "0.00"
    return output.getvalue()


def format_metric(value, digits, unit=""):
    if pd.isna(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",") + unit


def render_kpis(daily):
    snapshot = daily.groupby(["marketplace", "sku"], sort=False).tail(1)
    orders, buyouts = daily["orders"].sum(), daily["buyouts"].sum()
    profit = (daily["profit_per_buyout_rub"] * daily["buyouts"]).sum()
    stats = (
        ("Выручка", format_metric(daily["revenue_rub"].sum(), 0, " ₽")),
        ("Прибыль на выкуп", format_metric(ratio(profit, buyouts), 0, " ₽")),
        ("Доля выкупа", format_metric(ratio(buyouts, orders, 100), 1, "%")),
        ("Доля возвратов", format_metric(ratio(daily["returns"].sum(), orders, 100), 1, "%")),
        ("Средний запас", format_metric(snapshot["stock_days"].mean(), 1, " дн.")),
        ("Средний индекс цен", format_metric(daily["price_index"].mean(), 2)),
    )
    for column, (label, value) in zip(st.columns(len(stats)), stats):
        column.metric(label, value, border=True)


def render_chart(daily, thresholds):
    charts = {
        "Выручка по площадкам": ("revenue_rub",),
        "Заказы и выкупы": ("orders", "buyouts"),
        "Выкуп и возвраты": ("buyout_rate_pct", "return_rate_pct"),
        "Остатки": ("stock",),
        "Индекс цен": ("price_index",),
    }
    chart = st.selectbox("Показатель", list(charts))
    fields = charts[chart]
    if chart == "Выручка по площадкам":
        series = daily.assign(marketplace=daily["marketplace"].map(PLATFORMS)).pivot_table(
            index="date", columns="marketplace", values="revenue_rub", aggfunc="sum",
        )
    else:
        series = daily.groupby("date").agg(
            orders=("orders", "sum"), buyouts=("buyouts", "sum"), returns=("returns", "sum"),
            stock=("stock", "sum"), price_index=("price_index", "mean"),
        )
        order_count = series["orders"].replace(0, float("nan"))
        series["buyout_rate_pct"] = series["buyouts"] / order_count * 100
        series["return_rate_pct"] = series["returns"] / order_count * 100
        series = series[list(fields)].rename(columns=LABELS)
        if chart == "Индекс цен":
            series["Нижний порог"] = thresholds["price_index_min"]
            series["Верхний порог"] = thresholds["price_index_max"]
        if chart == "Выкуп и возвраты":
            series["Порог возвратов, %"] = thresholds["max_return_rate_pct"]
    series.index = pd.to_datetime(series.index).rename("Дата")
    st.line_chart(series, height=300)


def set_filters(interval, marketplace="all", skus=None):
    st.session_state.update(
        period_start=interval[0], period_end=interval[1], marketplace=marketplace, skus=skus or [],
    )


def reset_filters(date_bounds):
    st.session_state.pop("demo", None)
    set_filters(date_bounds)


def select_demo(date_bounds):
    chosen = DEMO_CASES.get(st.session_state.demo)
    if chosen:
        marketplace, sku, since = chosen
        set_filters((max(since, date_bounds[0]), date_bounds[1]), marketplace, [sku])


def reset_thresholds(defaults):
    for field in THRESHOLD_CONTROLS:
        st.session_state[field] = float(defaults[field])


def sidebar(rows, defaults):
    marketplaces = sorted({row["marketplace"] for row in rows}, reverse=True)
    skus = sorted({row["sku"] for row in rows})
    first_date = date.max
    last_dates = {}
    for row in rows:
        key = row["marketplace"], row["sku"]
        row_date = date.fromisoformat(row["date"])
        first_date = min(first_date, row_date)
        last_dates[key] = max(last_dates.get(key, row_date), row_date)
    date_bounds = first_date, max(last_dates.values())

    with st.sidebar:
        st.header("Фильтры")
        demos = [name for name, (market, sku, since) in DEMO_CASES.items()
                 if last_dates.get((market, sku), date.min) >= since]
        if demos:
            st.selectbox("Контрольный кейс", [None, *demos], key="demo",
                         format_func=lambda value: value or "Выберите кейс",
                         on_change=select_demo, args=(date_bounds,))
        st.button("Сбросить фильтры", on_click=reset_filters, args=(date_bounds,))
        st.session_state.setdefault("period_start", date_bounds[0])
        st.session_state.setdefault("period_end", date_bounds[1])
        first, last = st.columns(2)
        date_options = dict(value=None, min_value=date_bounds[0], max_value=date_bounds[1],
                            format="DD.MM.YYYY")
        start = first.date_input("Дата с", key="period_start", **date_options)
        end = last.date_input("Дата по", key="period_end", **date_options)
        marketplace = st.radio("Площадка", ["all", *marketplaces], horizontal=True,
                               format_func=lambda value: PLATFORMS.get(value, "Все"), key="marketplace")
        selection = st.multiselect("SKU", skus, key="skus", placeholder="Все товары")
        with st.expander("Пороги аномалий"):
            st.button("Вернуть пороги из справочника", on_click=reset_thresholds, args=(defaults,))
            for field in THRESHOLD_CONTROLS:
                st.session_state.setdefault(field, float(defaults[field]))
            thresholds = {
                field: st.number_input(label, min_value=low, max_value=high, step=step,
                                       value=None, key=field)
                for field, (label, low, high, step) in THRESHOLD_CONTROLS.items()
            }
    return (start, end), marketplace, selection, thresholds


def load_inputs():
    sources = st.session_state.get("sources")
    source_error = None
    if sources is None:
        try:
            sources = read_sources()
        except (OSError, ValueError) as error:
            source_error = error
            sources = (None, None, None)
    with st.sidebar.expander("Исходные файлы"):
        with st.form("upload"):
            uploads = (
                st.file_uploader("Wildberries", type="csv"),
                st.file_uploader("Ozon", type="csv"),
                st.file_uploader("Справочник SKU и пороги", type="json"),
            )
            applied = st.form_submit_button("Применить выгрузки")
        if applied and any(uploads):
            candidate = tuple(upload.getvalue() if upload else current
                              for upload, current in zip(uploads, sources))
            if any(item is None for item in candidate):
                st.error("Загрузите обе выгрузки и справочник.")
            else:
                try:
                    load_dataset(candidate)
                except (ValueError, KeyError, TypeError, csv.Error) as error:
                    st.error(f"Ошибка загрузки: {error}")
                else:
                    st.session_state.sources = sources = candidate
                    source_error = None
                    for key in ("period_start", "period_end", "marketplace", "skus", "demo",
                                *THRESHOLD_CONTROLS):
                        st.session_state.pop(key, None)
                    st.success("Выгрузки обновлены.")
        elif applied:
            st.info("Выберите хотя бы один файл.")
    if source_error:
        raise source_error
    dataset = load_dataset(sources)
    st.session_state.sources = sources
    return dataset


def render_dashboard(rows, daily, alerts, thresholds):
    render_kpis(daily)
    overview, journal, details = st.tabs(["Обзор", f"Аномалии · {len(alerts)}", "Данные и экспорт"])
    daily_display, alerts_display = display_frame(daily), display_frame(alerts)
    with overview:
        st.subheader("Динамика")
        render_chart(daily, thresholds)
        st.subheader("Сводка по товарам")
        per_marketplace = st.toggle("Разбить по площадкам", value=True)
        summary = display_frame(summarize(daily, per_marketplace))
        st.dataframe(summary.round(2), hide_index=True)
    with journal:
        selected = st.multiselect("Типы аномалий", list(RULES.values()), placeholder="Все аномалии")
        severity = st.selectbox("Критичность", ["Все", "Критическая", "Предупреждение"])
        visible_alerts = alerts_display
        if selected:
            visible_alerts = alerts_display[alerts_display[LABELS["rule"]].isin(selected)]
        if severity != "Все":
            visible_alerts = visible_alerts[visible_alerts[LABELS["severity"]].eq(severity)]
        if visible_alerts.empty:
            st.info("По выбранным условиям аномалий нет.")
        else:
            st.dataframe(visible_alerts.round(2), hide_index=True)
    with details:
        st.dataframe(daily_display.round(2), hide_index=True)
        excel_col, csv_col = st.columns(2)
        excel_col.download_button(
            "Скачать отчёт Excel", excel_report(summary, daily_display, visible_alerts),
            file_name="unitpulse_report.xlsx", on_click="ignore",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        keys = set(daily[KEYS].itertuples(index=False, name=None))
        visible_sources = (row for row in rows if tuple(row[key] for key in KEYS) in keys)
        csv_col.download_button(
            "Скачать объединённый CSV", marketplace_csv(visible_sources),
            file_name="marketplace_result.csv", mime="text/csv", on_click="ignore",
        )


def main():
    st.set_page_config(page_title="UnitPulse · WB и Ozon", layout="wide")
    st.title("UnitPulse · WB и Ozon")
    try:
        rows, catalog, defaults = load_inputs()
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        st.error(f"Не удалось прочитать исходные данные: {error}")
        return

    st.caption(f"{catalog.get('seller_name', 'Селлер маркетплейсов')} · {len(rows):,} строк в витрине")
    interval, marketplace, skus, thresholds = sidebar(rows, defaults)
    start, end = interval
    if start is None or end is None:
        st.info("Выберите начало и конец периода.")
        return
    if start > end:
        st.error("Дата начала должна быть не позже даты окончания.")
        return
    if any(value is None for value in thresholds.values()):
        st.info("Заполните пороги аномалий.")
        return
    if thresholds["price_index_min"] >= thresholds["price_index_max"]:
        st.error("Нижняя граница индекса цен должна быть меньше верхней.")
        return

    daily, alerts = calculate_dashboard(rows, thresholds)
    daily = select_rows(daily, interval, marketplace, skus)
    alerts = select_rows(alerts, interval, marketplace, skus)
    if daily.empty:
        st.info("За этот период по выбранным товарам данных нет.")
        return

    render_dashboard(rows, daily, alerts, thresholds)


if __name__ == "__main__":
    main()
