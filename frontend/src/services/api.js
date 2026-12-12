/**
 * Точка интеграции с реальным Backend / Python API (FastAPI / Flask).
 *
 * По умолчанию используется встроенный клиентский ETL на реальных файлах из src/data/
 * (USE_BACKEND_API = false), чтобы прототип работал оффлайн и на GitHub Pages.
 *
 * Для подключения серверного API команды:
 * 1. Укажите VITE_API_URL=http://localhost:8000 в .env
 * 2. Переключите USE_BACKEND_API = true
 */

import wbCsvRaw from '../data/wb_sales_export.csv?raw';
import ozonCsvRaw from '../data/ozon_sales_export.csv?raw';
import catalogJson from '../data/catalog_and_thresholds.json';
import { runEtlPipeline } from '../utils/etl';
import { enrichDailyMetrics } from '../utils/analytics';

export const USE_BACKEND_API = false;
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

/**
 * Загрузка исходных данных (из встроенных реальных файлов или с бэкенда)
 */
export async function loadInitialDataset() {
  if (!USE_BACKEND_API) {
    const { unifiedRows, etlReport } = runEtlPipeline(wbCsvRaw, ozonCsvRaw, catalogJson);
    const enrichedRows = enrichDailyMetrics(unifiedRows);
    return {
      catalog: catalogJson,
      rows: enrichedRows,
      etlReport,
      source: 'local-embedded',
    };
  }

  // Реальный запрос к Python-бэкенду (например, FastAPI)
  const response = await fetch(`${API_BASE_URL}/dataset`);
  if (!response.ok) {
    throw new Error(`Ошибка загрузки данных с сервера: ${response.status}`);
  }
  return response.json();
}

/**
 * Пример отправки пользовательских CSV/JSON файлов на бэкенд
 */
export async function uploadFilesToBackend({ wbFile, ozonFile, catalogFile }) {
  const formData = new FormData();
  if (wbFile) formData.append('wb_csv', wbFile);
  if (ozonFile) formData.append('ozon_csv', ozonFile);
  if (catalogFile) formData.append('catalog_json', catalogFile);

  const response = await fetch(`${API_BASE_URL}/etl/upload`, {
    method: 'POST',
    body: formData,
  });
  if (!response.ok) {
    throw new Error(`Ошибка ETL на сервере: ${response.status}`);
  }
  return response.json();
}
