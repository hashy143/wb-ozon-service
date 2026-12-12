import * as XLSX from 'xlsx';

/**
 * Экспорт отфильтрованных данных дашборда в многолистовой файл .xlsx.
 * Цифры в Excel строго совпадают с текущими фильтрами на экране.
 */
export function exportDashboardToExcel({ skuSummary, anomalies, filteredRows, filters, kpis }) {
  const wb = XLSX.utils.book_new();

  // Лист 1: Сводка по SKU
  const summaryRows = skuSummary.map((row) => ({
    'SKU': row.sku,
    'Площадка': row.marketplace,
    'Артикул МП': row.article,
    'Наименование': row.title,
    'Категория': row.category,
    'Заказано, шт': row.orders,
    'Выкуплено, шт': row.buyouts,
    'Возвраты, шт': row.returns,
    'Выручка, ₽': row.revenue,
    'Прибыль на 1 выкуп, ₽': row.unitProfit,
    'Доля выкупа, %': row.buyoutRate,
    'Доля возвратов, %': row.returnRate,
    'Остаток, шт': row.stock,
    'Запас, дней': row.stockDays,
    'Индекс цен (ср.)': row.priceIndex,
  }));

  // Добавляем итоговую строку
  summaryRows.push({
    'SKU': 'ИТОГО / СРЕДНЕЕ',
    'Площадка': filters.marketplace === 'all' ? 'Все' : filters.marketplace,
    'Артикул МП': `${filters.startDate} — ${filters.endDate}`,
    'Наименование': '',
    'Категория': '',
    'Заказано, шт': kpis.totalOrders,
    'Выкуплено, шт': kpis.totalBuyouts,
    'Возвраты, шт': kpis.totalReturns,
    'Выручка, ₽': kpis.totalRevenue,
    'Прибыль на 1 выкуп, ₽': kpis.avgUnitProfit,
    'Доля выкупа, %': kpis.buyoutRate,
    'Доля возвратов, %': kpis.returnRate,
    'Остаток, шт': '',
    'Запас, дней': kpis.avgStockDays,
    'Индекс цен (ср.)': kpis.avgPriceIndex,
  });

  const wsSummary = XLSX.utils.json_to_sheet(summaryRows);
  wsSummary['!cols'] = [
    { wch: 16 }, { wch: 14 }, { wch: 16 }, { wch: 36 }, { wch: 18 },
    { wch: 13 }, { wch: 14 }, { wch: 13 }, { wch: 14 }, { wch: 20 },
    { wch: 15 }, { wch: 16 }, { wch: 13 }, { wch: 13 }, { wch: 16 },
  ];
  XLSX.utils.book_append_sheet(wb, wsSummary, 'Сводка по SKU');

  // Лист 2: Аномалии
  const anomalyRows = anomalies.map((a) => ({
    'Дата': a.date,
    'Площадка': a.marketplace,
    'SKU': a.sku,
    'Товар': a.title,
    'Критичность': a.severity === 'critical' ? 'Критическая' : 'Предупреждение',
    'Причина срабатывания': a.reason,
    'Значение показателя': a.valueFormatted,
    'Порог': a.thresholdFormatted,
    'Детали': a.details,
  }));

  const wsAnomalies = XLSX.utils.json_to_sheet(
    anomalyRows.length > 0
      ? anomalyRows
      : [{ 'Статус': 'Аномалий по заданным фильтрам и порогам не обнаружено' }]
  );
  wsAnomalies['!cols'] = [
    { wch: 12 }, { wch: 14 }, { wch: 10 }, { wch: 34 }, { wch: 16 },
    { wch: 34 }, { wch: 18 }, { wch: 14 }, { wch: 42 },
  ];
  XLSX.utils.book_append_sheet(wb, wsAnomalies, 'Аномалии');

  // Лист 3: Детализация по дням
  const dailyRows = filteredRows.map((r) => ({
    'Дата': r.date,
    'Площадка': r.marketplace,
    'SKU': r.sku,
    'Артикул': r.article,
    'Товар': r.title,
    'Цена продажи, ₽': r.sellerPrice,
    'Цена конкурента, ₽': r.competitorPrice,
    'Индекс цен': r.priceIndex,
    'Заказы, шт': r.orders,
    'Выкупы, шт': r.buyouts,
    'Возвраты, шт': r.returns,
    'Выручка, ₽': r.revenue,
    'Комиссия, ₽': r.commissionRub,
    'Логистика, ₽': r.logisticsRub,
    'Себестоимость ед., ₽': r.costPrice,
    'Прибыль на выкуп, ₽': r.unitProfit,
    'Доля выкупа, %': r.buyoutRate,
    'Остаток, шт': r.stock,
    'Запас, дней': r.stockDays,
  }));
  const wsDaily = XLSX.utils.json_to_sheet(dailyRows);
  wsDaily['!cols'] = Array(19).fill({ wch: 15 });
  XLSX.utils.book_append_sheet(wb, wsDaily, 'Детализация по дням');

  const fileName = `UnitPulse_Отчет_${filters.startDate}_${filters.endDate}.xlsx`;
  XLSX.writeFile(wb, fileName);
  return fileName;
}
