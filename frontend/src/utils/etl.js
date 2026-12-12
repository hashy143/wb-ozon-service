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

const WB = {
  marketplace: 'Wildberries', prefix: 'WB', catalogId: 'wb_id', delimiter: ';',
  date: 'Дата', article: 'Артикул_WB', title: 'Наименование',
  sellerPrice: 'Цена_со_скидкой_руб', competitorPrice: 'Цена_конкурента_руб',
  orders: 'Заказано_шт', buyouts: 'Выкуплено_шт', returns: 'Возвраты_шт',
  stock: 'Остаток_склад_шт', commission: 'Комиссия_МП_проц',
  logistics: 'Логистика_итого_руб',
  parseDate: normalizeWbDate,
};

const OZON = {
  marketplace: 'Ozon', prefix: 'Ozon', catalogId: 'ozon_id', delimiter: ',',
  date: 'report_date', article: 'ozon_sku', title: 'product_name',
  sellerPrice: 'seller_price', competitorPrice: 'market_benchmark_price',
  orders: 'orders_cnt', buyouts: 'delivered_cnt', returns: 'returned_cnt',
  stock: 'stock_balance', commission: 'commission_rub', logistics: 'logistics_rub',
  parseDate: (value) => String(value || '').trim(),
};

function normalizeRow(row, columns, product, article) {
  const sellerPrice = toNum(row[columns.sellerPrice]);
  const buyouts = toNum(row[columns.buyouts]);
  const revenue = buyouts * sellerPrice;
  const commission = toNum(row[columns.commission]);

  let commissionRub = commission;
  let commissionPct = revenue > 0 ? Number((commission / revenue * 100).toFixed(1)) : 0;
  if (columns === WB) {
    commissionRub = Number((revenue * (commission / 100)).toFixed(2));
    commissionPct = commission;
  }

  return {
    date: columns.parseDate(row[columns.date]),
    marketplace: columns.marketplace,
    sku: product.sku,
    article,
    title: product.title || String(row[columns.title] || '').trim(),
    category: product.category || 'Без категории',
    costPrice: toNum(product.cost_price),
    basePrice: toNum(product.base_price),
    sellerPrice,
    competitorPrice: toNum(row[columns.competitorPrice]),
    orders: toNum(row[columns.orders]),
    buyouts,
    returns: toNum(row[columns.returns]),
    stock: toNum(row[columns.stock]),
    commissionRub,
    commissionPct,
    logisticsRub: toNum(row[columns.logistics]),
  };
}

export function runEtlPipeline(wbCsvText, ozonCsvText, catalog) {
  const products = catalog?.products || [];
  const unifiedRows = [];
  const unmatchedArticles = new Set();
  const wbRows = parseCsv(wbCsvText, WB.delimiter);
  const ozonRows = parseCsv(ozonCsvText, OZON.delimiter);
  let trimmedSpacesCount = 0;

  for (const [columns, rows] of [[WB, wbRows], [OZON, ozonRows]]) {
    const productsByArticle = new Map(
      products.map((product) => [product[columns.catalogId].trim(), product]),
    );
    for (const row of rows) {
      const rawArticle = String(row[columns.article] || '');
      const article = rawArticle.trim();
      if (article !== rawArticle) trimmedSpacesCount += 1;

      const product = productsByArticle.get(article);
      if (!product) {
        unmatchedArticles.add(`${columns.prefix}:${article}`);
        continue;
      }
      unifiedRows.push(normalizeRow(row, columns, product, article));
    }
  }

  const totalInputRows = wbRows.length + ozonRows.length;
  const lostRows = totalInputRows - unifiedRows.length;
  const etlReport = {
    wbRowsCount: wbRows.length,
    ozonRowsCount: ozonRows.length,
    totalInputRows,
    totalOutputRows: unifiedRows.length,
    lostRows,
    trimmedSpacesCount,
    unmatchedArticles: Array.from(unmatchedArticles),
    isHealthy: lostRows === 0 && unmatchedArticles.size === 0,
  };
  return { unifiedRows, etlReport };
}
