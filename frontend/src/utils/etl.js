/**
 * Клиентский ETL-модуль для нормализации выгрузок Wildberries и Ozon
 * и объединения их со справочником SKU (catalog_and_thresholds.json).
 */

/**
 * Простой надёжный парсер CSV с поддержкой BOM и разделителей (';' или ',')
 */
export function parseCsv(text, delimiter = ',') {
  const csv = text.replace(/^\uFEFF/, '');
  const records = [];
  let record = [];
  let field = '';
  let quoted = false;
  let closedQuote = false;

  function finishField() {
    record.push(field);
    field = '';
    closedQuote = false;
  }

  function finishRecord() {
    finishField();
    if (record.length > 1 || record[0].trim()) records.push(record);
    record = [];
  }

  for (let index = 0; index < csv.length; index += 1) {
    const char = csv[index];
    if (quoted) {
      if (char === '"' && csv[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (char === '"') {
        quoted = false;
        closedQuote = true;
      } else {
        field += char;
      }
    } else if (char === delimiter) {
      finishField();
    } else if (char === '\r' || char === '\n') {
      finishRecord();
      if (char === '\r' && csv[index + 1] === '\n') index += 1;
    } else if (char === '"' && !field && !closedQuote) {
      quoted = true;
    } else if (closedQuote) {
      throw new Error('В CSV есть символы после закрывающей кавычки.');
    } else {
      field += char;
    }
  }

  if (quoted) throw new Error('В CSV есть незакрытая кавычка.');
  finishRecord();
  const [header, ...body] = records;
  if (!header) return [];
  const columns = header.map((name) => name.trim());
  if (new Set(columns).size !== columns.length) {
    throw new Error('В CSV есть повторяющиеся названия столбцов.');
  }
  return body.map((values, index) => {
    if (values.length !== columns.length) {
      throw new Error(`Запись CSV №${index + 2}: неверное количество полей.`);
    }
    return Object.fromEntries(columns.map((column, i) => [column, values[i]]));
  });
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

function requiredNumber(value, column) {
  const raw = String(value ?? '').replace(',', '.').trim();
  const number = Number(raw);
  if (!raw || !Number.isFinite(number)) {
    throw new Error(`Некорректное число в столбце «${column}»: ${value ?? 'пусто'}.`);
  }
  return number;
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
  const day = columns.parseDate(row[columns.date]);
  const timestamp = Date.parse(day);
  if (!Number.isFinite(timestamp) || new Date(timestamp).toISOString().slice(0, 10) !== day) {
    throw new Error(`${columns.marketplace}: неверная дата ${row[columns.date]}.`);
  }
  const sellerPrice = requiredNumber(row[columns.sellerPrice], columns.sellerPrice);
  const counts = {};
  for (const field of ['orders', 'buyouts', 'returns', 'stock']) {
    const column = columns[field];
    const count = requiredNumber(row[column], column);
    if (!Number.isInteger(count) || count < 0) {
      throw new Error(`В столбце «${column}» нужно целое неотрицательное число.`);
    }
    counts[field] = count;
  }
  const { buyouts } = counts;
  const revenue = buyouts * sellerPrice;
  const commission = requiredNumber(row[columns.commission], columns.commission);
  const costPrice = requiredNumber(product.cost_price, 'cost_price');
  const competitorValue = row[columns.competitorPrice]?.trim();
  const competitorPrice = competitorValue && competitorValue.toLowerCase() !== 'nan'
    ? requiredNumber(competitorValue, columns.competitorPrice)
    : null;
  if (sellerPrice < 0 || costPrice < 0 || competitorPrice < 0) {
    throw new Error(`Отрицательная цена или себестоимость у ${product.sku}.`);
  }

  let commissionRub = commission;
  let commissionPct = revenue > 0 ? Number((commission / revenue * 100).toFixed(1)) : 0;
  if (columns === WB) {
    commissionRub = revenue * commission / 100;
    commissionPct = commission;
  }

  return {
    date: day,
    marketplace: columns.marketplace,
    sku: product.sku,
    article,
    title: product.title || String(row[columns.title] || '').trim(),
    category: product.category || 'Без категории',
    costPrice,
    basePrice: toNum(product.base_price),
    sellerPrice,
    competitorPrice,
    ...counts,
    commissionRub,
    commissionPct,
    logisticsRub: requiredNumber(row[columns.logistics], columns.logistics),
  };
}

export function runEtlPipeline(wbCsvText, ozonCsvText, catalog) {
  const products = catalog?.products;
  if (!Array.isArray(products) || !products.length) {
    throw new Error('В справочнике нет товаров.');
  }
  const skuSet = new Set();
  for (const product of products) {
    const sku = product.sku?.trim();
    if (!sku || skuSet.has(sku)) throw new Error(`Пустой или повторяющийся SKU: ${sku}.`);
    skuSet.add(sku);
  }
  const unifiedRows = [];
  const unmatchedArticles = new Set();
  const wbRows = parseCsv(wbCsvText, WB.delimiter);
  const ozonRows = parseCsv(ozonCsvText, OZON.delimiter);
  let trimmedSpacesCount = 0;

  for (const [columns, rows] of [[WB, wbRows], [OZON, ozonRows]]) {
    const productsByArticle = new Map();
    for (const product of products) {
      const article = product[columns.catalogId]?.replace(/\s/g, '');
      if (!article || productsByArticle.has(article)) {
        throw new Error(`Пустой или повторяющийся артикул ${columns.marketplace}: ${article}.`);
      }
      productsByArticle.set(article, product);
    }
    for (const row of rows) {
      const rawArticle = String(row[columns.article] || '');
      const article = rawArticle.replace(/\s/g, '');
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
  if (!totalInputRows) throw new Error('В выгрузках нет строк.');
  if (!unifiedRows.length) throw new Error('Артикулы выгрузок отсутствуют в справочнике.');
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
