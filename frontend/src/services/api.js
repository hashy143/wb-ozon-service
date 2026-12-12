import { runEtlPipeline } from '../utils/etl';
import { enrichDailyMetrics } from '../utils/analytics';

const apiUrl = import.meta.env.VITE_API_URL || '/api';
const clientOnly = import.meta.env.VITE_CLIENT_ONLY === 'true';

async function requestDataset(options) {
  const response = await fetch(`${apiUrl}/dataset`, options);
  const dataset = await response.json();
  if (!response.ok) {
    throw new Error(dataset.error || `Ошибка загрузки данных: ${response.status}`);
  }
  return dataset;
}

function buildLocalDataset({ wbCsv, ozonCsv, catalog }) {
  const { unifiedRows, etlReport } = runEtlPipeline(wbCsv, ozonCsv, catalog);
  return { catalog, rows: enrichDailyMetrics(unifiedRows), etlReport };
}

export function loadInitialDataset({ wbCsv, ozonCsv, catalog }) {
  if (clientOnly) {
    return Promise.resolve(buildLocalDataset({ wbCsv, ozonCsv, catalog }));
  }
  return requestDataset();
}

export function processDataset(input) {
  if (clientOnly) return Promise.resolve(buildLocalDataset(input));
  return requestDataset({
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
}
