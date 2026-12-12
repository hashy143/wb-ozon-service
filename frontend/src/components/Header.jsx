import React from 'react';
import {
  BarChart3,
  CheckCircle2,
  AlertTriangle,
  Download,
  Upload,
  Sun,
  Moon,
  SlidersHorizontal,
} from 'lucide-react';

export default function Header({
  sellerName,
  etlReport,
  theme,
  onToggleTheme,
  onExportExcel,
  onOpenUpload,
  onToggleMobileSidebar,
}) {
  return (
    <header className="topbar">
      <div className="topbar-left">
        <button
          className="icon-btn mobile-only"
          onClick={onToggleMobileSidebar}
          title="Открыть фильтры"
          aria-label="Открыть фильтры"
        >
          <SlidersHorizontal size={18} />
        </button>

        <div className="brand">
          <div className="brand-icon">
            <BarChart3 size={20} />
          </div>
          <div>
            <div className="brand-title">UnitPulse</div>
            <div className="brand-subtitle">{sellerName}</div>
          </div>
        </div>

        {etlReport && (
          <button
            className={`etl-badge ${etlReport.isHealthy ? 'etl-ok' : 'etl-warn'}`}
            onClick={onOpenUpload}
            title="Нажмите, чтобы посмотреть детали ETL или загрузить новые файлы"
          >
            {etlReport.isHealthy ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
            <span>
              ETL: {etlReport.totalOutputRows}/{etlReport.totalInputRows} строк
              {etlReport.trimmedSpacesCount > 0
                ? ` • очищено пробелов: ${etlReport.trimmedSpacesCount}`
                : ''}
            </span>
          </button>
        )}
      </div>

      <div className="topbar-actions">
        <button className="btn btn-secondary" onClick={onOpenUpload}>
          <Upload size={16} />
          <span>Загрузить CSV / JSON</span>
        </button>

        <button className="btn btn-primary" onClick={onExportExcel}>
          <Download size={16} />
          <span>Скачать Excel</span>
        </button>

        <button
          className="icon-btn"
          onClick={onToggleTheme}
          title={theme === 'dark' ? 'Светлая тема' : 'Тёмная тема'}
          aria-label="Переключить тему"
        >
          {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
        </button>
      </div>
    </header>
  );
}
