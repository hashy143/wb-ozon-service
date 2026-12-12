/**
 * Клиентский ETL-модуль для нормализации выгрузок Wildberries и Ozon
 * и объединения их со справочником SKU (catalog_and_thresholds.json).
 */

/**
 * Простой надёжный парсер CSV с поддержкой BOM и разделителей (';' или ',')
 */
export function parseCsv(text, delimiter = ',') {
  const cleanText = text.replace(/^\uFEFF/, '').trim();
  if (!cleanText) return [];

  const lines = cleanText.split(/\r?\n/).filter((line) => line.trim() !== '');
  if (lines.length < 2) return [];

  const headers = lines[0].split(delimiter).map((h) => h.trim().replace(/^"|"$/g, ''));
  const rows = [];

  for (let i = 1; i < lines.length; i++) {
    const values = lines[i].split(delimiter).map((v) => v.replace(/^"|"$/g, ''));
    const row = {};
    headers.forEach((header, idx) => {
      row[header] = values[idx] !== undefined ? values[idx] : '';
    });
    rows.push(row);
  }
  return rows;
}

/**
 * Преобразование даты WB (ДД.ММ.ГГГГ) в единый формат YYYY-MM-DD
 */
function normalizeWbDate(rawDate) {
  const trimmed = String(rawDate || '').trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) return trimmed;
  const parts = trimmed.split('.');
  if (parts.length === 3) {
    const [dd, mm, yyyy] = parts;
    return `${yyyy}-${mm.padStart(2, '0')}-${dd.padStart(2, '0')}`;
  }
  return trimmed;
}

function toNum(val) {
  const n = Number(String(val ?? '0').replace(',', '.').trim());
  return Number.isFinite(n) ? n : 0;
}

/**
 * Основной ETL-пайплайн:
 * 1. Очищает лишние пробелы в артикулах
 * 2. Приводит даты и колонки к единой схеме
 * 3. Переводит комиссию WB из процентов в рубли (от выручки)
 * 4. Маппит артикулы на общий SKU и добавляет себестоимость из справочника
 * 5. Возвращает объединённый массив + отчёт контроля целостности (etlReport)
 */
export function runEtlPipeline(wbCsvText, ozonCsvText, catalog) {
  const products = catalog?.products || [];
  const wbToProduct = new Map(products.map((p) => [p.wb_id.trim(), p]));
  const ozonToProduct = new Map(products.map((p) => [p.ozon_id.trim(), p]));

  const wbRaw = parseCsv(wbCsvText, ';');
  const ozonRaw = parseCsv(ozonCsvText, ',');

  let trimmedSpacesCount = 0;
  const unmatchedArticles = new Set();
  const unifiedRows = [];

  // Обработка Wildberries
  wbRaw.forEach((row) => {
    const rawArticle = String(row['Артикул_WB'] || '');
    const cleanArticle = rawArticle.trim();
    if (rawArticle !== cleanArticle) {
      trimmedSpacesCount += 1;
    }

    const product = wbToProduct.get(cleanArticle);
    if (!product) {
      unmatchedArticles.add(`WB:${cleanArticle}`);
      return;
    }

    const sellerPrice = toNum(row['Цена_со_скидкой_руб']);
    const competitorPrice = toNum(row['Цена_конкурента_руб']);
    const orders = toNum(row['Заказано_шт']);
    const buyouts = toNum(row['Выкуплено_шт']);
    const returns = toNum(row['Возвраты_шт']);
    const stock = toNum(row['Остаток_склад_шт']);
    const commissionPct = toNum(row['Комиссия_МП_проц']);
    const logisticsRub = toNum(row['Логистика_итого_руб']);

    // Выручка и перевод комиссии WB из % в рубли
    const revenue = buyouts * sellerPrice;
    const commissionRub = Number((revenue * (commissionPct / 100)).toFixed(2));

    unifiedRows.push({
      date: normalizeWbDate(row['Дата']),
      marketplace: 'Wildberries',
      sku: product.sku,
      article: cleanArticle,
      title: product.title || String(row['Наименование'] || '').trim(),
      category: product.category || 'Без категории',
      costPrice: toNum(product.cost_price),
      basePrice: toNum(product.base_price),
      sellerPrice,
      competitorPrice,
      orders,
      buyouts,
      returns,
      stock,
      commissionRub,
      commissionPct,
      logisticsRub,
    });
  });

  // Обработка Ozon
  ozonRaw.forEach((row) => {
    const rawArticle = String(row['ozon_sku'] || '');
    const cleanArticle = rawArticle.trim();
    if (rawArticle !== cleanArticle) {
      trimmedSpacesCount += 1;
    }

    const product = ozonToProduct.get(cleanArticle);
    if (!product) {
      unmatchedArticles.add(`Ozon:${cleanArticle}`);
      return;
    }

    const sellerPrice = toNum(row['seller_price']);
    const competitorPrice = toNum(row['market_benchmark_price']);
    const orders = toNum(row['orders_cnt']);
    const buyouts = toNum(row['delivered_cnt']);
    const returns = toNum(row['returned_cnt']);
    const stock = toNum(row['stock_balance']);
    const commissionRub = toNum(row['commission_rub']);
    const logisticsRub = toNum(row['logistics_rub']);
    const revenue = buyouts * sellerPrice;

    unifiedRows.push({
      date: String(row['report_date'] || '').trim(),
      marketplace: 'Ozon',
      sku: product.sku,
      article: cleanArticle,
      title: product.title || String(row['product_name'] || '').trim(),
      category: product.category || 'Без категории',
      costPrice: toNum(product.cost_price),
      basePrice: toNum(product.base_price),
      sellerPrice,
      competitorPrice,
      orders,
      buyouts,
      returns,
      stock,
      commissionRub,
      commissionPct: revenue > 0 ? Number(((commissionRub / revenue) * 100).toFixed(1)) : 0,
      logisticsRub,
    });
  });

  const expectedRows = wbRaw.length + ozonRaw.length;
  const lostRows = expectedRows - unifiedRows.length;

  const etlReport = {
    wbRowsCount: wbRaw.length,
    ozonRowsCount: ozonRaw.length,
    totalInputRows: expectedRows,
    totalOutputRows: unifiedRows.length,
    lostRows,
    trimmedSpacesCount,
    unmatchedArticles: Array.from(unmatchedArticles),
    isHealthy: lostRows === 0 && unmatchedArticles.size === 0,
  };

  return { unifiedRows, etlReport };
}
