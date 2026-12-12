/**
 * Модуль расчёта 5 ключевых метрик юнит-экономики и детекции аномалий.
 * Формулы строго соответствуют ТЗ кейса.
 */

/**
 * Обогащение ежедневных строк расчётными метриками (включая скользящее среднее за 7 дней).
 */
export function enrichDailyMetrics(unifiedRows) {
  // Группируем по (marketplace + sku) и сортируем по дате
  const groups = new Map();
  unifiedRows.forEach((row) => {
    const key = `${row.marketplace}__${row.sku}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({ ...row });
  });

  const enriched = [];

  groups.forEach((rows) => {
    rows.sort((a, b) => a.date.localeCompare(b.date));

    rows.forEach((r, idx) => {
      // 1. Выручка = Выкуплено_шт × Цена_продажи
      const revenue = r.buyouts * r.sellerPrice;

      // 2. Чистая прибыль итого и на 1 выкуп (юнит-экономика)
      const totalProfit =
        r.buyouts > 0
          ? revenue - r.commissionRub - r.logisticsRub - r.buyouts * r.costPrice
          : 0;
      const unitProfit = r.buyouts > 0 ? totalProfit / r.buyouts : 0;

      // 3. Доля выкупа и доля возвратов
      const buyoutRate = r.orders > 0 ? (r.buyouts / r.orders) * 100 : 0;
      const returnRate = r.orders > 0 ? (r.returns / r.orders) * 100 : 0;

      // 4. Оборачиваемость (запас в днях) = Текущий_остаток / Среднесуточные_выкупы_за_7_дней
      const winStart = Math.max(0, idx - 6);
      const windowSlice = rows.slice(winStart, idx + 1);
      const avgBuyouts7d =
        windowSlice.reduce((sum, item) => sum + item.buyouts, 0) / windowSlice.length;

      let stockDays = 0;
      if (r.stock <= 0) {
        stockDays = 0;
      } else if (avgBuyouts7d > 0) {
        stockDays = r.stock / avgBuyouts7d;
      } else {
        stockDays = 99;
      }

      // 5. Индекс цен = Цена_селлера / Цена_конкурента
      const priceIndex = r.competitorPrice > 0 ? r.sellerPrice / r.competitorPrice : 1;

      // Базовая линия заказов за предыдущие 7 дней (для детекции падения продаж)
      const prevStart = Math.max(0, idx - 7);
      const prevSlice = rows.slice(prevStart, idx);
      const prevAvgOrders7d =
        prevSlice.length >= 3
          ? prevSlice.reduce((sum, item) => sum + item.orders, 0) / prevSlice.length
          : null;

      const salesDropPct =
        prevAvgOrders7d && prevAvgOrders7d > 0
          ? ((prevAvgOrders7d - r.orders) / prevAvgOrders7d) * 100
          : 0;

      enriched.push({
        ...r,
        revenue: Number(revenue.toFixed(2)),
        totalProfit: Number(totalProfit.toFixed(2)),
        unitProfit: Number(unitProfit.toFixed(2)),
        buyoutRate: Number(buyoutRate.toFixed(1)),
        returnRate: Number(returnRate.toFixed(1)),
        avgBuyouts7d: Number(avgBuyouts7d.toFixed(2)),
        stockDays: Number(stockDays.toFixed(1)),
        priceIndex: Number(priceIndex.toFixed(3)),
        prevAvgOrders7d: prevAvgOrders7d !== null ? Number(prevAvgOrders7d.toFixed(1)) : null,
        salesDropPct: Number(salesDropPct.toFixed(1)),
      });
    });
  });

  return enriched.sort((a, b) => a.date.localeCompare(b.date) || a.sku.localeCompare(b.sku));
}

/**
 * Фильтрация витрины по периоду, площадке и списку SKU
 */
export function filterRows(rows, { startDate, endDate, marketplace, selectedSkus }) {
  return rows.filter((r) => {
    if (startDate && r.date < startDate) return false;
    if (endDate && r.date > endDate) return false;
    if (marketplace && marketplace !== 'all' && r.marketplace !== marketplace) return false;
    if (selectedSkus && selectedSkus.length > 0 && !selectedSkus.includes(r.sku)) return false;
    return true;
  });
}

/**
 * Расчёт сводных KPI для верхних карточек
 */
export function aggregateKpis(rows) {
  if (!rows.length) {
    return {
      totalRevenue: 0,
      totalOrders: 0,
      totalBuyouts: 0,
      totalReturns: 0,
      avgUnitProfit: 0,
      buyoutRate: 0,
      returnRate: 0,
      avgStockDays: 0,
      avgPriceIndex: 0,
      outOfStockCount: 0,
    };
  }

  let totalRevenue = 0;
  let totalProfit = 0;
  let totalOrders = 0;
  let totalBuyouts = 0;
  let totalReturns = 0;
  let priceIndexSum = 0;

  // Для запаса в днях берём актуальное значение на последнюю дату периода для каждой пары (МП + SKU)
  const latestByPair = new Map();

  rows.forEach((r) => {
    totalRevenue += r.revenue;
    totalProfit += r.totalProfit;
    totalOrders += r.orders;
    totalBuyouts += r.buyouts;
    totalReturns += r.returns;
    priceIndexSum += r.priceIndex;

    const pairKey = `${r.marketplace}__${r.sku}`;
    const prev = latestByPair.get(pairKey);
    if (!prev || r.date >= prev.date) {
      latestByPair.set(pairKey, r);
    }
  });

  const latestRows = Array.from(latestByPair.values());
  const avgStockDays =
    latestRows.length > 0
      ? latestRows.reduce((s, r) => s + r.stockDays, 0) / latestRows.length
      : 0;
  const outOfStockCount = latestRows.filter((r) => r.stock <= 0).length;

  return {
    totalRevenue: Math.round(totalRevenue),
    totalOrders,
    totalBuyouts,
    totalReturns,
    avgUnitProfit: totalBuyouts > 0 ? Math.round(totalProfit / totalBuyouts) : 0,
    buyoutRate: totalOrders > 0 ? Number(((totalBuyouts / totalOrders) * 100).toFixed(1)) : 0,
    returnRate: totalOrders > 0 ? Number(((totalReturns / totalOrders) * 100).toFixed(1)) : 0,
    avgStockDays: Number(avgStockDays.toFixed(1)),
    avgPriceIndex: Number((priceIndexSum / rows.length).toFixed(2)),
    outOfStockCount,
  };
}

/**
 * Сводная таблица по SKU (режим 'pair' = SKU + Площадка, режим 'sku' = агрегация по SKU)
 */
export function aggregateBySku(rows, groupMode = 'pair') {
  const map = new Map();

  rows.forEach((r) => {
    const key = groupMode === 'pair' ? `${r.sku}__${r.marketplace}` : r.sku;
    if (!map.has(key)) {
      map.set(key, {
        key,
        sku: r.sku,
        marketplace: groupMode === 'pair' ? r.marketplace : 'WB + Ozon',
        article: groupMode === 'pair' ? r.article : `${r.sku}`,
        title: r.title,
        category: r.category,
        costPrice: r.costPrice,
        orders: 0,
        buyouts: 0,
        returns: 0,
        revenue: 0,
        totalProfit: 0,
        commissionRub: 0,
        logisticsRub: 0,
        priceIndexSum: 0,
        daysCount: 0,
        latestDate: r.date,
        latestStock: r.stock,
        latestStockDays: r.stockDays,
        latestPriceIndex: r.priceIndex,
        latestByMp: new Map(),
      });
    }

    const acc = map.get(key);
    acc.orders += r.orders;
    acc.buyouts += r.buyouts;
    acc.returns += r.returns;
    acc.revenue += r.revenue;
    acc.totalProfit += r.totalProfit;
    acc.commissionRub += r.commissionRub;
    acc.logisticsRub += r.logisticsRub;
    acc.priceIndexSum += r.priceIndex;
    acc.daysCount += 1;

    const mpPrev = acc.latestByMp.get(r.marketplace);
    if (!mpPrev || r.date >= mpPrev.date) {
      acc.latestByMp.set(r.marketplace, r);
    }

    if (r.date >= acc.latestDate) {
      acc.latestDate = r.date;
      acc.latestStock = r.stock;
      acc.latestStockDays = r.stockDays;
      acc.latestPriceIndex = r.priceIndex;
    }
  });

  return Array.from(map.values()).map((acc) => {
    const mpEntries = Array.from(acc.latestByMp.values());
    const currentStock =
      groupMode === 'pair'
        ? acc.latestStock
        : mpEntries.reduce((s, item) => s + item.stock, 0);
    const currentStockDays =
      groupMode === 'pair'
        ? acc.latestStockDays
        : mpEntries.length > 0
          ? Number((mpEntries.reduce((s, item) => s + item.stockDays, 0) / mpEntries.length).toFixed(1))
          : 0;

    return {
      key: acc.key,
      sku: acc.sku,
      marketplace: acc.marketplace,
      article: acc.article,
      title: acc.title,
      category: acc.category,
      costPrice: acc.costPrice,
      orders: acc.orders,
      buyouts: acc.buyouts,
      returns: acc.returns,
      revenue: Math.round(acc.revenue),
      totalProfit: Math.round(acc.totalProfit),
      unitProfit: acc.buyouts > 0 ? Math.round(acc.totalProfit / acc.buyouts) : 0,
      buyoutRate: acc.orders > 0 ? Number(((acc.buyouts / acc.orders) * 100).toFixed(1)) : 0,
      returnRate: acc.orders > 0 ? Number(((acc.returns / acc.orders) * 100).toFixed(1)) : 0,
      stock: currentStock,
      stockDays: currentStockDays,
      priceIndex: acc.daysCount > 0 ? Number((acc.priceIndexSum / acc.daysCount).toFixed(2)) : 1,
      latestPriceIndex: Number(acc.latestPriceIndex.toFixed(2)),
    };
  });
}

/**
 * Построение временного ряда по дням для графиков динамики
 */
export function buildDailySeries(rows) {
  const byDate = new Map();

  rows.forEach((r) => {
    if (!byDate.has(r.date)) {
      byDate.set(r.date, {
        date: r.date,
        label: r.date.slice(5).split('-').reverse().join('.'), // ДД.ММ
        revenueTotal: 0,
        revenueWB: 0,
        revenueOzon: 0,
        orders: 0,
        buyouts: 0,
        returns: 0,
        stock: 0,
        priceIndexSum: 0,
        count: 0,
      });
    }
    const d = byDate.get(r.date);
    d.revenueTotal += r.revenue;
    if (r.marketplace === 'Wildberries') d.revenueWB += r.revenue;
    if (r.marketplace === 'Ozon') d.revenueOzon += r.revenue;
    d.orders += r.orders;
    d.buyouts += r.buyouts;
    d.returns += r.returns;
    d.stock += r.stock;
    d.priceIndexSum += r.priceIndex;
    d.count += 1;
  });

  return Array.from(byDate.values())
    .sort((a, b) => a.date.localeCompare(b.date))
    .map((d) => ({
      ...d,
      revenueTotal: Math.round(d.revenueTotal),
      revenueWB: Math.round(d.revenueWB),
      revenueOzon: Math.round(d.revenueOzon),
      buyoutRate: d.orders > 0 ? Number(((d.buyouts / d.orders) * 100).toFixed(1)) : 0,
      returnRate: d.orders > 0 ? Number(((d.returns / d.orders) * 100).toFixed(1)) : 0,
      priceIndex: d.count > 0 ? Number((d.priceIndexSum / d.count).toFixed(3)) : 1,
    }));
}

/**
 * Детектор аномалий с настраиваемыми порогами из UI.
 * Выявляет:
 *  1. Ценовые отклонения (индекс цен > max или < min)
 *  2. Падение заказов (>= sales_drop_pct относительно 7-дневного базового уровня)
 *  3. Всплеск возвратов (доля возвратов >= max_return_rate_pct)
 *  4. Дефицит / обнуление остатков (stock === 0 -> critical, stockDays < min_stock_days -> warning)
 */
export function detectAnomalies(rows, thresholds) {
  const anomalies = [];

  rows.forEach((r) => {
    // 1. Выход индекса цен за коридор
    if (r.priceIndex > thresholds.price_index_max) {
      anomalies.push({
        id: `${r.date}-${r.marketplace}-${r.sku}-price-high`,
        date: r.date,
        marketplace: r.marketplace,
        sku: r.sku,
        title: r.title,
        type: 'price',
        severity: r.priceIndex >= thresholds.price_index_max + 0.1 ? 'critical' : 'warning',
        reason: 'Завышенная цена (индекс выше коридора)',
        valueFormatted: r.priceIndex.toFixed(2),
        thresholdFormatted: `≤ ${thresholds.price_index_max}`,
        rawValue: r.priceIndex,
        details: `Наша цена ${r.sellerPrice} ₽ vs рынок ${r.competitorPrice} ₽`,
      });
    } else if (r.priceIndex < thresholds.price_index_min) {
      anomalies.push({
        id: `${r.date}-${r.marketplace}-${r.sku}-price-low`,
        date: r.date,
        marketplace: r.marketplace,
        sku: r.sku,
        title: r.title,
        type: 'price',
        severity: 'warning',
        reason: 'Цена ниже рыночного коридора',
        valueFormatted: r.priceIndex.toFixed(2),
        thresholdFormatted: `≥ ${thresholds.price_index_min}`,
        rawValue: r.priceIndex,
        details: `Наша цена ${r.sellerPrice} ₽ vs рынок ${r.competitorPrice} ₽`,
      });
    }

    // 2. Резкое падение заказов
    if (r.prevAvgOrders7d !== null && r.prevAvgOrders7d >= 6 && r.salesDropPct >= thresholds.sales_drop_pct) {
      anomalies.push({
        id: `${r.date}-${r.marketplace}-${r.sku}-sales-drop`,
        date: r.date,
        marketplace: r.marketplace,
        sku: r.sku,
        title: r.title,
        type: 'sales',
        severity: r.salesDropPct >= 60 ? 'critical' : 'warning',
        reason: 'Падение заказов к 7-дневной базе',
        valueFormatted: `-${r.salesDropPct.toFixed(1)}%`,
        thresholdFormatted: `-${thresholds.sales_drop_pct}%`,
        rawValue: r.salesDropPct,
        details: `Заказов: ${r.orders} шт (среднее за 7 дн: ${r.prevAvgOrders7d} шт)`,
      });
    }

    // 3. Всплеск возвратов
    if (r.orders >= 5 && r.returnRate >= thresholds.max_return_rate_pct) {
      anomalies.push({
        id: `${r.date}-${r.marketplace}-${r.sku}-returns`,
        date: r.date,
        marketplace: r.marketplace,
        sku: r.sku,
        title: r.title,
        type: 'returns',
        severity: r.returnRate >= 25 ? 'critical' : 'warning',
        reason: 'Высокая доля возвратов',
        valueFormatted: `${r.returnRate.toFixed(1)}%`,
        thresholdFormatted: `≤ ${thresholds.max_return_rate_pct}%`,
        rawValue: r.returnRate,
        details: `Возвратов: ${r.returns} из ${r.orders} заказов (выкуп ${r.buyoutRate}%)`,
      });
    }

    // 4. Обнуление или низкий остаток
    if (r.stock <= 0) {
      anomalies.push({
        id: `${r.date}-${r.marketplace}-${r.sku}-oos`,
        date: r.date,
        marketplace: r.marketplace,
        sku: r.sku,
        title: r.title,
        type: 'stock',
        severity: 'critical',
        reason: 'Обнуление остатков (Out-of-Stock)',
        valueFormatted: '0 шт (0 дн)',
        thresholdFormatted: `≥ ${thresholds.min_stock_days} дн`,
        rawValue: 0,
        details: 'Товар закончился на складе, продажи остановлены',
      });
    } else if (r.stockDays < thresholds.min_stock_days) {
      anomalies.push({
        id: `${r.date}-${r.marketplace}-${r.sku}-low-stock`,
        date: r.date,
        marketplace: r.marketplace,
        sku: r.sku,
        title: r.title,
        type: 'stock',
        severity: r.stockDays <= 2 ? 'critical' : 'warning',
        reason: 'Низкий запас на складе',
        valueFormatted: `${r.stockDays.toFixed(1)} дн`,
        thresholdFormatted: `≥ ${thresholds.min_stock_days} дн`,
        rawValue: r.stockDays,
        details: `Остаток: ${r.stock} шт (выкупы 7д: ${r.avgBuyouts7d} шт/дн)`,
      });
    }
  });

  // Сортировка: сначала свежие даты, затем критические выше предупреждений
  return anomalies.sort((a, b) => {
    const dateDiff = b.date.localeCompare(a.date);
    if (dateDiff !== 0) return dateDiff;
    if (a.severity !== b.severity) return a.severity === 'critical' ? -1 : 1;
    return a.sku.localeCompare(b.sku);
  });
}
