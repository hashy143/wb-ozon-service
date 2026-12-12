import React, { useMemo, useState } from 'react';
import { AlertOctagon, AlertTriangle, Filter } from 'lucide-react';

const TYPE_OPTIONS = [
  { value: 'all', label: 'Все типы' },
  { value: 'price', label: 'Индекс цен' },
  { value: 'sales', label: 'Падение заказов' },
  { value: 'returns', label: 'Возвраты' },
  { value: 'stock', label: 'Остатки / OOS' },
];

export default function AnomaliesTable({ anomalies, onFocusAnomaly }) {
  const [typeFilter, setTypeFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [limit, setLimit] = useState(25);

  const filtered = useMemo(() => {
    return anomalies.filter((a) => {
      if (typeFilter !== 'all' && a.type !== typeFilter) return false;
      if (severityFilter !== 'all' && a.severity !== severityFilter) return false;
      return true;
    });
  }, [anomalies, typeFilter, severityFilter]);

  const criticalCount = anomalies.filter((a) => a.severity === 'critical').length;

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <div className="title-with-badge">
            <h2>Журнал аномалий</h2>
            <span className="count-pill">{anomalies.length}</span>
            {criticalCount > 0 && (
              <span className="count-pill pill-critical">
                Критических: {criticalCount}
              </span>
            )}
          </div>
          <p className="card-sub">
            Автоматическое выявление отклонений по текущим порогам из сайдбара
          </p>
        </div>

        <div className="table-controls">
          <div className="select-wrap">
            <Filter size={14} />
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            >
              {TYPE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>

          <div className="segmented segmented-sm">
            <button
              className={`segmented-btn ${severityFilter === 'all' ? 'active' : ''}`}
              onClick={() => setSeverityFilter('all')}
            >
              Все
            </button>
            <button
              className={`segmented-btn ${severityFilter === 'critical' ? 'active' : ''}`}
              onClick={() => setSeverityFilter('critical')}
            >
              Критические
            </button>
            <button
              className={`segmented-btn ${severityFilter === 'warning' ? 'active' : ''}`}
              onClick={() => setSeverityFilter('warning')}
            >
              Предупреждения
            </button>
          </div>
        </div>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th>Дата</th>
              <th>Площадка</th>
              <th>SKU</th>
              <th>Причина срабатывания</th>
              <th>Значение</th>
              <th>Порог</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="empty-cell">
                  По выбранным условиям аномалий не обнаружено
                </td>
              </tr>
            ) : (
              filtered.slice(0, limit).map((a) => (
                <tr
                  key={a.id}
                  className="clickable-row"
                  onClick={() => onFocusAnomaly(a)}
                  title="Нажмите, чтобы отфильтровать дашборд по этому SKU и площадке"
                >
                  <td className="mono">{a.date}</td>
                  <td>
                    <span
                      className={`mp-badge ${
                        a.marketplace === 'Wildberries' ? 'mp-wb' : 'mp-ozon'
                      }`}
                    >
                      {a.marketplace}
                    </span>
                  </td>
                  <td>
                    <div className="mono bold">{a.sku}</div>
                    <div className="cell-sub">{a.title}</div>
                  </td>
                  <td>
                    <div className="reason-cell">
                      {a.severity === 'critical' ? (
                        <AlertOctagon size={15} className="text-bad" />
                      ) : (
                        <AlertTriangle size={15} className="text-warn" />
                      )}
                      <div>
                        <div>{a.reason}</div>
                        <div className="cell-sub">{a.details}</div>
                      </div>
                    </div>
                  </td>
                  <td
                    className={`mono bold ${
                      a.severity === 'critical' ? 'text-bad' : 'text-warn'
                    }`}
                  >
                    {a.valueFormatted}
                  </td>
                  <td className="mono cell-sub">{a.thresholdFormatted}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {filtered.length > limit && (
        <div className="table-footer">
          <button
            className="btn btn-secondary"
            onClick={() => setLimit((prev) => prev + 30)}
          >
            Показать ещё ({filtered.length - limit} скрыто)
          </button>
        </div>
      )}
    </section>
  );
}
