import React, { useEffect, useMemo, useState } from 'react';
import Header from './components/Header';
import Sidebar from './components/Sidebar';
import KpiCards from './components/KpiCards';
import DynamicsCharts from './components/DynamicsCharts';
import SkuTable from './components/SkuTable';
import AnomaliesTable from './components/AnomaliesTable';
import UploadModal from './components/UploadModal';
import ToastContainer from './components/ToastContainer';

import wbCsvRawDefault from './data/wb_sales_export.csv?raw';
import ozonCsvRawDefault from './data/ozon_sales_export.csv?raw';
import catalogDefault from './data/catalog_and_thresholds.json';

import { loadInitialDataset, processDataset } from './services/api';
import {
  filterRows,
  aggregateKpis,
  aggregateBySku,
  buildDailySeries,
  detectAnomalies,
} from './utils/analytics';
import { exportDashboardToExcel } from './utils/exportExcel';

function fullPeriod({ rows, catalog }) {
  return {
    startDate: rows[0]?.date || catalog.period.start,
    endDate: rows.at(-1)?.date || catalog.period.end,
  };
}

export default function App() {
  const [theme, setTheme] = useState('dark');
  const [catalog, setCatalog] = useState(catalogDefault);
  const [rawSources, setRawSources] = useState({
    wbCsv: wbCsvRawDefault,
    ozonCsv: ozonCsvRawDefault,
  });
  const [allRows, setAllRows] = useState([]);
  const [etlReport, setEtlReport] = useState(null);

  const [filters, setFilters] = useState({
    startDate: catalogDefault.period.start,
    endDate: catalogDefault.period.end,
    marketplace: 'all',
    selectedSkus: [],
  });

  const [thresholds, setThresholds] = useState({
    ...catalogDefault.default_thresholds,
  });

  const [groupMode, setGroupMode] = useState('pair');
  const [uploadOpen, setUploadOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [toasts, setToasts] = useState([]);

  const addToast = (message, type = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3200);
  };

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useEffect(() => {
    loadInitialDataset({
      wbCsv: wbCsvRawDefault,
      ozonCsv: ozonCsvRawDefault,
      catalog: catalogDefault,
    })
      .then((res) => {
        setCatalog(res.catalog);
        setAllRows(res.rows);
        setEtlReport(res.etlReport);
        setThresholds({ ...res.catalog.default_thresholds });
        if (res.rawSources) setRawSources(res.rawSources);
        setFilters((prev) => ({
          ...prev,
          ...fullPeriod(res),
        }));
      })
      .catch((err) => {
        addToast(err.message || 'Ошибка инициализации данных', 'warning');
      });
  }, []);

  const dateBounds = useMemo(() => {
    if (!allRows.length) {
      return { min: catalog.period.start, max: catalog.period.end };
    }
    const dates = allRows.map((r) => r.date).sort();
    return { min: dates[0], max: dates[dates.length - 1] };
  }, [allRows, catalog]);

  const filteredRows = useMemo(
    () => filterRows(allRows, filters),
    [allRows, filters]
  );

  const kpis = useMemo(() => aggregateKpis(filteredRows), [filteredRows]);
  const dailySeries = useMemo(() => buildDailySeries(filteredRows), [filteredRows]);
  const skuSummary = useMemo(
    () => aggregateBySku(filteredRows, groupMode),
    [filteredRows, groupMode]
  );
  const anomalies = useMemo(
    () => detectAnomalies(filteredRows, thresholds),
    [filteredRows, thresholds]
  );

  const handleProcessFiles = async ({ wbFile, ozonFile, catalogFile }) => {
    const nextWb = wbFile ? await wbFile.text() : rawSources.wbCsv;
    const nextOzon = ozonFile ? await ozonFile.text() : rawSources.ozonCsv;
    const nextCatalog = catalogFile
      ? JSON.parse(await catalogFile.text())
      : catalog;

    const dataset = await processDataset({
      wbCsv: nextWb,
      ozonCsv: nextOzon,
      catalog: nextCatalog,
    });
    const nextReport = dataset.etlReport;

    setRawSources({ wbCsv: nextWb, ozonCsv: nextOzon });
    setCatalog(dataset.catalog);
    setAllRows(dataset.rows);
    setEtlReport(nextReport);
    setFilters({
      ...fullPeriod(dataset),
      marketplace: 'all',
      selectedSkus: [],
    });

    if (nextCatalog.default_thresholds) {
      setThresholds({ ...nextCatalog.default_thresholds });
    }

    addToast(
      `ETL завершён: загружено ${nextReport.totalOutputRows} строк (ошибок: ${nextReport.lostRows})`,
      'success'
    );
  };

  const handleExportExcel = () => {
    const fileName = exportDashboardToExcel({
      skuSummary,
      anomalies,
      filteredRows,
      filters,
      kpis,
    });
    addToast(`Отчёт выгружен: ${fileName}`, 'success');
  };

  // Быстрый выбор контрольного кейса из сайдбара
  const handleApplyPresetCase = (preset) => {
    setFilters({
      startDate: preset.startDate,
      endDate: preset.endDate,
      marketplace: preset.marketplace,
      selectedSkus: [preset.sku],
    });
    setMobileSidebarOpen(false);
    addToast(`Открыт кейс: ${preset.label} — ${preset.desc}`, 'info');
  };

  const handleResetFilters = () => {
    setFilters({
      startDate: dateBounds.min,
      endDate: dateBounds.max,
      marketplace: 'all',
      selectedSkus: [],
    });
    addToast('Фильтры сброшены на весь период', 'info');
  };

  const handleResetThresholds = () => {
    setThresholds({ ...catalog.default_thresholds });
    addToast('Пороги аномалий сброшены к базовым из справочника', 'info');
  };

  const handleFocusSku = (sku, marketplace) => {
    setFilters((prev) => ({
      ...prev,
      marketplace:
        marketplace === 'Wildberries' || marketplace === 'Ozon'
          ? marketplace
          : prev.marketplace,
      selectedSkus: [sku],
    }));
    addToast(`Фильтр применён: ${sku}`, 'info');
  };

  return (
    <div className="app-shell">
      <Header
        sellerName={catalog.seller_name}
        etlReport={etlReport}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
        onExportExcel={handleExportExcel}
        onOpenUpload={() => setUploadOpen(true)}
        onToggleMobileSidebar={() => setMobileSidebarOpen((v) => !v)}
      />

      <div className="workspace">
        <Sidebar
          filters={filters}
          onChangeFilters={setFilters}
          dateBounds={dateBounds}
          products={catalog.products}
          thresholds={thresholds}
          onChangeThresholds={setThresholds}
          onResetThresholds={handleResetThresholds}
          onResetFilters={handleResetFilters}
          onApplyPresetCase={handleApplyPresetCase}
          mobileOpen={mobileSidebarOpen}
          onCloseMobile={() => setMobileSidebarOpen(false)}
        />

        <main className="main-content">
          <KpiCards kpis={kpis} thresholds={thresholds} />

          <DynamicsCharts
            dailySeries={dailySeries}
            thresholds={thresholds}
            theme={theme}
          />

          <AnomaliesTable
            anomalies={anomalies}
            onFocusAnomaly={(a) => handleFocusSku(a.sku, a.marketplace)}
          />

          <SkuTable
            rows={skuSummary}
            thresholds={thresholds}
            groupMode={groupMode}
            onChangeGroupMode={setGroupMode}
            onSelectSku={handleFocusSku}
          />
        </main>
      </div>

      <UploadModal
        isOpen={uploadOpen}
        onClose={() => setUploadOpen(false)}
        etlReport={etlReport}
        onProcessFiles={handleProcessFiles}
      />

      <ToastContainer toasts={toasts} />
    </div>
  );
}
