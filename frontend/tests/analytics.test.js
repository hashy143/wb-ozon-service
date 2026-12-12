import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { detectAnomalies, enrichDailyMetrics } from '../src/utils/analytics.js';
import { parseCsv, runEtlPipeline } from '../src/utils/etl.js';

test('CSV preserves delimiters, newlines and escaped quotes inside fields', () => {
  const rows = parseCsv('\uFEFFid,title\r\n1,"Кружка, 450 мл"\r\n2,"две\nстроки ""кавычки"""\r\n');
  assert.deepEqual(rows, [{ id: '1', title: 'Кружка, 450 мл' }, { id: '2', title: 'две\nстроки "кавычки"' }]);
  assert.throws(() => parseCsv('id,title\r\n1,"не закрыто'), /незакрытая кавычка/);
});

test('demo calculations use the full calendar window and unrounded percentages', () => {
  const file = (name) => readFileSync(new URL(`../src/data/${name}`, import.meta.url), 'utf8');
  const catalog = JSON.parse(file('catalog_and_thresholds.json'));
  const { unifiedRows } = runEtlPipeline(file('wb_sales_export.csv'), file('ozon_sales_export.csv'), catalog);
  const rows = enrichDailyMetrics(unifiedRows);
  assert.equal(rows.length, 480);
  assert.equal(rows[0].stockDays, null);
  assert.equal(detectAnomalies(rows, catalog.default_thresholds).length, 438);
  assert.throws(() => enrichDailyMetrics([unifiedRows[0], unifiedRows[0]]), /Повтор/);
});
