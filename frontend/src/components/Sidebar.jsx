import React from 'react';
import {
  Calendar,
  Store,
  Package,
  Sliders,
  RotateCcw,
  Zap,
  X,
} from 'lucide-react';

const CONTROL_CASES = [
  {
    id: 'wb-105',
    label: 'WB SKU-105',
    desc: 'Ценовая война и обвал заказов',
    marketplace: 'Wildberries',
    sku: 'SKU-105',
    startDate: '2026-12-01',
    endDate: '2026-12-09',
    badge: 'price',
  },
  {
    id: 'wb-106',
    label: 'WB SKU-106',
    desc: 'Всплеск возвратов (>30%)',
    marketplace: 'Wildberries',
    sku: 'SKU-106',
    startDate: '2026-11-28',
    endDate: '2026-12-09',
    badge: 'returns',
  },
  {
    id: 'wb-104',
    label: 'WB SKU-104',
    desc: 'Дефицит остатков (0 шт)',
    marketplace: 'Wildberries',
    sku: 'SKU-104',
    startDate: '2026-11-29',
    endDate: '2026-12-09',
    badge: 'stock',
  },
  {
    id: 'oz-102',
    label: 'Ozon SKU-102',
    desc: 'Завышенная цена (+18%)',
    marketplace: 'Ozon',
    sku: 'SKU-102',
    startDate: '2026-12-01',
    endDate: '2026-12-09',
    badge: 'price',
  },
];

export default function Sidebar({
  filters,
  onChangeFilters,
  dateBounds,
  products,
  thresholds,
  onChangeThresholds,
  onResetThresholds,
  onResetFilters,
  onApplyPresetCase,
  mobileOpen,
  onCloseMobile,
}) {
  const toggleSku = (sku) => {
    const exists = filters.selectedSkus.includes(sku);
    const next = exists
      ? filters.selectedSkus.filter((s) => s !== sku)
      : [...filters.selectedSkus, sku];
    onChangeFilters({ ...filters, selectedSkus: next });
  };

  const setQuickPeriod = (days) => {
    if (!dateBounds.max) return;
    if (days === 30) {
      onChangeFilters({
        ...filters,
        startDate: dateBounds.min,
        endDate: dateBounds.max,
      });
      return;
    }
    const end = new Date(dateBounds.max);
    const start = new Date(end);
    start.setDate(end.getDate() - (days - 1));
    const startStr = start.toISOString().slice(0, 10);
    onChangeFilters({
      ...filters,
      startDate: startStr < dateBounds.min ? dateBounds.min : startStr,
      endDate: dateBounds.max,
    });
  };

  return (
    <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
      <div className="sidebar-mobile-head mobile-only">
        <strong>Фильтры и пороги</strong>
        <button className="icon-btn" onClick={onCloseMobile}>
          <X size={18} />
        </button>
      </div>

      {/* Быстрый переход к контрольным аномалиям */}
      <div className="sidebar-section">
        <div className="sidebar-title">
          <Zap size={15} />
          <span>Контрольные кейсы (Демо)</span>
        </div>
        <div className="preset-grid">
          {CONTROL_CASES.map((c) => (
            <button
              key={c.id}
              className="preset-card"
              onClick={() => onApplyPresetCase(c)}
              title={`Отфильтровать: ${c.label} (${c.startDate} — ${c.endDate})`}
            >
              <div className="preset-head">
                <span className="mono">{c.label}</span>
                <span className={`dot dot-${c.badge}`} />
              </div>
              <div className="preset-desc">{c.desc}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Период */}
      <div className="sidebar-section">
        <div className="sidebar-title-row">
          <div className="sidebar-title">
            <Calendar size={15} />
            <span>Период</span>
          </div>
          <button className="link-btn" onClick={onResetFilters}>
            Сбросить всё
          </button>
        </div>

        <div className="quick-pills">
          <button className="pill" onClick={() => setQuickPeriod(30)}>
            30 дн
          </button>
          <button className="pill" onClick={() => setQuickPeriod(10)}>
            10 дн
          </button>
          <button className="pill" onClick={() => setQuickPeriod(7)}>
            7 дн
          </button>
        </div>

        <div className="date-grid">
          <label className="field">
            <span>От</span>
            <input
              type="date"
              value={filters.startDate}
              min={dateBounds.min}
              max={filters.endDate || dateBounds.max}
              onChange={(e) =>
                onChangeFilters({ ...filters, startDate: e.target.value })
              }
            />
          </label>
          <label className="field">
            <span>До</span>
            <input
              type="date"
              value={filters.endDate}
              min={filters.startDate || dateBounds.min}
              max={dateBounds.max}
              onChange={(e) =>
                onChangeFilters({ ...filters, endDate: e.target.value })
              }
            />
          </label>
        </div>
      </div>

      {/* Площадка */}
      <div className="sidebar-section">
        <div className="sidebar-title">
          <Store size={15} />
          <span>Площадка</span>
        </div>
        <div className="segmented">
          {[
            { value: 'all', label: 'Все' },
            { value: 'Wildberries', label: 'WB' },
            { value: 'Ozon', label: 'Ozon' },
          ].map((opt) => (
            <button
              key={opt.value}
              className={`segmented-btn ${
                filters.marketplace === opt.value ? 'active' : ''
              }`}
              onClick={() =>
                onChangeFilters({ ...filters, marketplace: opt.value })
              }
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* SKU */}
      <div className="sidebar-section">
        <div className="sidebar-title-row">
          <div className="sidebar-title">
            <Package size={15} />
            <span>Товары (SKU)</span>
          </div>
          {filters.selectedSkus.length > 0 && (
            <button
              className="link-btn"
              onClick={() => onChangeFilters({ ...filters, selectedSkus: [] })}
            >
              Все ({products.length})
            </button>
          )}
        </div>
        <div className="sku-checklist">
          {products.map((p) => {
            const checked = filters.selectedSkus.includes(p.sku);
            return (
              <label key={p.sku} className={`sku-check ${checked ? 'checked' : ''}`}>
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggleSku(p.sku)}
                />
                <span className="mono sku-code">{p.sku}</span>
                <span className="sku-name" title={p.title}>
                  {p.title}
                </span>
              </label>
            );
          })}
        </div>
      </div>

      {/* Пороги аномалий */}
      <div className="sidebar-section">
        <div className="sidebar-title-row">
          <div className="sidebar-title">
            <Sliders size={15} />
            <span>Пороги аномалий</span>
          </div>
          <button
            className="link-btn"
            onClick={onResetThresholds}
            title="Вернуть базовые пороги из JSON"
          >
            <RotateCcw size={13} />
          </button>
        </div>

        <div className="threshold-list">
          <label className="threshold-item">
            <div className="threshold-head">
              <span>Падение заказов ≥</span>
              <strong className="mono">{thresholds.sales_drop_pct}%</strong>
            </div>
            <input
              type="range"
              min="10"
              max="80"
              step="5"
              value={thresholds.sales_drop_pct}
              onChange={(e) =>
                onChangeThresholds({
                  ...thresholds,
                  sales_drop_pct: Number(e.target.value),
                })
              }
            />
          </label>

          <label className="threshold-item">
            <div className="threshold-head">
              <span>Макс. возвраты ≥</span>
              <strong className="mono">{thresholds.max_return_rate_pct}%</strong>
            </div>
            <input
              type="range"
              min="5"
              max="45"
              step="1"
              value={thresholds.max_return_rate_pct}
              onChange={(e) =>
                onChangeThresholds({
                  ...thresholds,
                  max_return_rate_pct: Number(e.target.value),
                })
              }
            />
          </label>

          <div className="threshold-pair">
            <label className="field">
              <span>Индекс цен мин.</span>
              <input
                type="number"
                step="0.02"
                min="0.5"
                max="1.0"
                value={thresholds.price_index_min}
                onChange={(e) =>
                  onChangeThresholds({
                    ...thresholds,
                    price_index_min: Number(e.target.value),
                  })
                }
              />
            </label>
            <label className="field">
              <span>Индекс цен макс.</span>
              <input
                type="number"
                step="0.02"
                min="1.0"
                max="2.0"
                value={thresholds.price_index_max}
                onChange={(e) =>
                  onChangeThresholds({
                    ...thresholds,
                    price_index_max: Number(e.target.value),
                  })
                }
              />
            </label>
          </div>

          <label className="threshold-item">
            <div className="threshold-head">
              <span>Мин. запас &lt;</span>
              <strong className="mono">{thresholds.min_stock_days} дн</strong>
            </div>
            <input
              type="range"
              min="1"
              max="21"
              step="1"
              value={thresholds.min_stock_days}
              onChange={(e) =>
                onChangeThresholds({
                  ...thresholds,
                  min_stock_days: Number(e.target.value),
                })
              }
            />
          </label>
        </div>
      </div>
    </aside>
  );
}
