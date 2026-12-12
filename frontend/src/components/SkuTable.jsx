import React, { useMemo, useState } from 'react';
import { ArrowUpDown, Search } from 'lucide-react';

const formatRub = (n) => new Intl.NumberFormat('ru-RU').format(n) + ' ₽';

export default function SkuTable({
  rows,
  thresholds,
  groupMode,
  onChangeGroupMode,
  onSelectSku,
}) {
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState({ key: 'revenue', dir: 'desc' });

  const handleSort = (key) => {
    setSortBy((prev) =>
      prev.key === key
        ? { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' }
        : { key, dir: 'desc' }
    );
  };

  const sortedRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = q
      ? rows.filter(
          (r) =>
            r.sku.toLowerCase().includes(q) ||
            r.title.toLowerCase().includes(q) ||
            r.marketplace.toLowerCase().includes(q)
        )
      : rows;

    return [...filtered].sort((a, b) => {
      const av = a[sortBy.key];
      const bv = b[sortBy.key];
      const cmp =
        typeof av === 'string' ? av.localeCompare(bv) : Number(av) - Number(bv);
      return sortBy.dir === 'asc' ? cmp : -cmp;
    });
  }, [rows, search, sortBy]);

  const columns = [
    { key: 'sku', label: 'SKU' },
    { key: 'marketplace', label: 'Площадка' },
    { key: 'title', label: 'Товар' },
    { key: 'revenue', label: 'Выручка' },
    { key: 'unitProfit', label: 'Прибыль / выкуп' },
    { key: 'buyoutRate', label: 'Доля выкупа' },
    { key: 'stockDays', label: 'Запас, дн' },
    { key: 'priceIndex', label: 'Индекс цен' },
  ];

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2>Сводка юнит-экономики по SKU</h2>
          <p className="card-sub">Нажмите на строку, чтобы отфильтровать графики по товару</p>
        </div>

        <div className="table-controls">
          <div className="search-box">
            <Search size={15} />
            <input
              type="text"
              placeholder="Поиск SKU или названия..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="segmented segmented-sm">
            <button
              className={`segmented-btn ${groupMode === 'pair' ? 'active' : ''}`}
              onClick={() => onChangeGroupMode('pair')}
            >
              SKU + Площадка
            </button>
            <button
              className={`segmented-btn ${groupMode === 'sku' ? 'active' : ''}`}
              onClick={() => onChangeGroupMode('sku')}
            >
              Общий SKU
            </button>
          </div>
        </div>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              {columns.map((col) => (
                <th key={col.key} onClick={() => handleSort(col.key)}>
                  <span className="th-inner">
                    {col.label}
                    <ArrowUpDown size={13} className="sort-ico" />
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sortedRows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="empty-cell">
                  По текущим фильтрам товары не найдены
                </td>
              </tr>
            ) : (
              sortedRows.map((r) => {
                const badReturn = r.returnRate >= thresholds.max_return_rate_pct;
                const badStock = r.stock === 0 || (r.stockDays !== null && r.stockDays < thresholds.min_stock_days);
                const badPrice =
                  r.priceIndex > thresholds.price_index_max ||
                  (r.priceIndex !== null && r.priceIndex < thresholds.price_index_min);

                return (
                  <tr
                    key={r.key}
                    className="clickable-row"
                    onClick={() => onSelectSku(r.sku, r.marketplace)}
                  >
                    <td className="mono bold">{r.sku}</td>
                    <td>
                      <span
                        className={`mp-badge ${
                          r.marketplace === 'Wildberries'
                            ? 'mp-wb'
                            : r.marketplace === 'Ozon'
                              ? 'mp-ozon'
                              : 'mp-all'
                        }`}
                      >
                        {r.marketplace}
                      </span>
                    </td>
                    <td>
                      <div className="cell-title">{r.title}</div>
                      <div className="cell-sub">{r.category} • Себест.: {r.costPrice} ₽</div>
                    </td>
                    <td className="mono">{formatRub(r.revenue)}</td>
                    <td className={`mono ${r.unitProfit < 150 ? 'text-warn' : 'text-good'}`}>
                      {formatRub(r.unitProfit)}
                    </td>
                    <td className={`mono ${badReturn ? 'text-bad bold' : ''}`}>
                      {r.buyoutRate}%
                      <span className="cell-sub block">возвр. {r.returnRate}%</span>
                    </td>
                    <td className={`mono ${r.stock === 0 ? 'text-bad bold' : badStock ? 'text-warn' : ''}`}>
                      {r.stockDays === null ? '—' : `${r.stockDays.toFixed(1)} дн`}
                      <span className="cell-sub block">ост. {r.stock} шт</span>
                    </td>
                    <td className={`mono ${badPrice ? 'text-bad bold' : ''}`}>
                      {r.priceIndex?.toFixed(2) ?? '—'}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
