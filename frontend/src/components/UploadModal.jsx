import React, { useState } from 'react';
import { X, UploadCloud, CheckCircle2, FileSpreadsheet, FileJson } from 'lucide-react';

export default function UploadModal({ isOpen, onClose, etlReport, onProcessFiles }) {
  const [wbFile, setWbFile] = useState(null);
  const [ozonFile, setOzonFile] = useState(null);
  const [catalogFile, setCatalogFile] = useState(null);
  const [error, setError] = useState('');

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!wbFile && !ozonFile && !catalogFile) {
      setError('Выберите хотя бы один файл для обновления данных.');
      return;
    }
    try {
      await onProcessFiles({ wbFile, ozonFile, catalogFile });
      setWbFile(null);
      setOzonFile(null);
      setCatalogFile(null);
      onClose();
    } catch (err) {
      setError(err.message || 'Не удалось обработать файлы.');
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3>ETL-контроль и загрузка файлов</h3>
          <button className="icon-btn" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        {etlReport && (
          <div className="etl-summary-box">
            <div className="etl-summary-head">
              <CheckCircle2 size={18} className="text-good" />
              <strong>Статус текущей нормализации</strong>
            </div>
            <div className="etl-stats-grid">
              <div>
                <span>Wildberries (CSV `;`):</span>
                <strong className="mono">{etlReport.wbRowsCount} строк</strong>
              </div>
              <div>
                <span>Ozon (CSV `,`):</span>
                <strong className="mono">{etlReport.ozonRowsCount} строк</strong>
              </div>
              <div>
                <span>Итого в витрине:</span>
                <strong className="mono">{etlReport.totalOutputRows} строк</strong>
              </div>
              <div>
                <span>Потеряно строк:</span>
                <strong className="mono">{etlReport.lostRows}</strong>
              </div>
              <div>
                <span>Очищено пробелов в артикулах:</span>
                <strong className="mono">{etlReport.trimmedSpacesCount ?? '—'}</strong>
              </div>
              <div>
                <span>Несопоставленных SKU:</span>
                <strong className="mono">{etlReport.unmatchedArticles.length}</strong>
              </div>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="upload-form">
          <p className="card-sub">
            Вы можете загрузить новые выгрузки для пересчёта прямо в браузере (или оставить
            встроенные реальные данные кейса):
          </p>

          <label className="file-drop">
            <FileSpreadsheet size={18} />
            <div>
              <strong>Wildberries CSV (разделитель `;`)</strong>
              <span>{wbFile ? wbFile.name : 'wb_sales_export.csv (необязательно)'}</span>
            </div>
            <input
              type="file"
              accept=".csv"
              onChange={(e) => setWbFile(e.target.files?.[0] || null)}
            />
          </label>

          <label className="file-drop">
            <FileSpreadsheet size={18} />
            <div>
              <strong>Ozon CSV (разделитель `,`)</strong>
              <span>{ozonFile ? ozonFile.name : 'ozon_sales_export.csv (необязательно)'}</span>
            </div>
            <input
              type="file"
              accept=".csv"
              onChange={(e) => setOzonFile(e.target.files?.[0] || null)}
            />
          </label>

          <label className="file-drop">
            <FileJson size={18} />
            <div>
              <strong>Справочник SKU и порогов (JSON)</strong>
              <span>
                {catalogFile ? catalogFile.name : 'catalog_and_thresholds.json (необязательно)'}
              </span>
            </div>
            <input
              type="file"
              accept=".json"
              onChange={(e) => setCatalogFile(e.target.files?.[0] || null)}
            />
          </label>

          {error && <div className="form-error">{error}</div>}

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Закрыть
            </button>
            <button type="submit" className="btn btn-primary">
              <UploadCloud size={16} />
              <span>Применить и пересчитать</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
