import React, { useState } from 'react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Legend,
} from 'recharts';

const TABS = [
  { id: 'revenue', label: 'Выручка (WB vs Ozon)' },
  { id: 'orders', label: 'Заказы и выкупы' },
  { id: 'price', label: 'Индекс цен' },
  { id: 'returns', label: 'Выкуп и возвраты (%)' },
  { id: 'stock', label: 'Остатки на складе' },
];

export default function DynamicsCharts({ dailySeries, thresholds, theme }) {
  const [activeTab, setActiveTab] = useState('revenue');

  const gridColor = theme === 'dark' ? '#263042' : '#e5e7eb';
  const textColor = theme === 'dark' ? '#94a3b8' : '#64748b';
  const tooltipBg = theme === 'dark' ? '#131b2b' : '#ffffff';
  const tooltipBorder = theme === 'dark' ? '#263042' : '#e2e8f0';

  const tooltipStyle = {
    backgroundColor: tooltipBg,
    border: `1px solid ${tooltipBorder}`,
    borderRadius: '10px',
    fontSize: '12px',
  };

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2>Динамика показателей</h2>
          <p className="card-sub">По дням с учётом выбранных фильтров и порогов</p>
        </div>
        <div className="tabs">
          {TABS.map((t) => (
            <button
              key={t.id}
              className={`tab-btn ${activeTab === t.id ? 'active' : ''}`}
              onClick={() => setActiveTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="chart-box">
        {dailySeries.length === 0 ? (
          <div className="empty-state">Нет данных за выбранный период</div>
        ) : (
          <ResponsiveContainer width="100%" height={300}>
            {activeTab === 'revenue' ? (
              <AreaChart data={dailySeries}>
                <defs>
                  <linearGradient id="wbGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#9333ea" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#9333ea" stopOpacity={0.02} />
                  </linearGradient>
                  <linearGradient id="ozGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2563eb" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#2563eb" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" stroke={textColor} fontSize={12} />
                <YAxis
                  stroke={textColor}
                  fontSize={12}
                  tickFormatter={(v) => `${Math.round(v / 1000)}к`}
                />
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(v) => [`${Number(v).toLocaleString('ru-RU')} ₽`]}
                />
                <Legend />
                <Area
                  type="monotone"
                  dataKey="revenueWB"
                  name="Wildberries"
                  stroke="#9333ea"
                  strokeWidth={2}
                  fill="url(#wbGrad)"
                />
                <Area
                  type="monotone"
                  dataKey="revenueOzon"
                  name="Ozon"
                  stroke="#2563eb"
                  strokeWidth={2}
                  fill="url(#ozGrad)"
                />
              </AreaChart>
            ) : activeTab === 'orders' ? (
              <BarChart data={dailySeries}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" stroke={textColor} fontSize={12} />
                <YAxis stroke={textColor} fontSize={12} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
                <Bar dataKey="orders" name="Заказано, шт" fill="#6366f1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="buyouts" name="Выкуплено, шт" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="returns" name="Возвраты, шт" fill="#ef4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            ) : activeTab === 'price' ? (
              <LineChart data={dailySeries}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" stroke={textColor} fontSize={12} />
                <YAxis domain={['auto', 'auto']} stroke={textColor} fontSize={12} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
                <ReferenceLine
                  y={thresholds.price_index_max}
                  stroke="#ef4444"
                  strokeDasharray="4 4"
                  label={{ value: `Макс ${thresholds.price_index_max}`, fill: '#ef4444', fontSize: 11 }}
                />
                <ReferenceLine
                  y={thresholds.price_index_min}
                  stroke="#f59e0b"
                  strokeDasharray="4 4"
                  label={{ value: `Мин ${thresholds.price_index_min}`, fill: '#f59e0b', fontSize: 11 }}
                />
                <ReferenceLine y={1.0} stroke={textColor} strokeDasharray="2 2" />
                <Line
                  type="monotone"
                  dataKey="priceIndex"
                  name="Индекс цен (ср.)"
                  stroke="#3b82f6"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                />
              </LineChart>
            ) : activeTab === 'returns' ? (
              <LineChart data={dailySeries}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" stroke={textColor} fontSize={12} />
                <YAxis stroke={textColor} fontSize={12} unit="%" />
                <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v}%`]} />
                <Legend />
                <ReferenceLine
                  y={thresholds.max_return_rate_pct}
                  stroke="#ef4444"
                  strokeDasharray="4 4"
                  label={{
                    value: `Порог возвратов ${thresholds.max_return_rate_pct}%`,
                    fill: '#ef4444',
                    fontSize: 11,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="buyoutRate"
                  name="Доля выкупа, %"
                  stroke="#10b981"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="returnRate"
                  name="Доля возвратов, %"
                  stroke="#ef4444"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                />
              </LineChart>
            ) : (
              <AreaChart data={dailySeries}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" stroke={textColor} fontSize={12} />
                <YAxis stroke={textColor} fontSize={12} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
                <Area
                  type="monotone"
                  dataKey="stock"
                  name="Суммарный остаток, шт"
                  stroke="#0ea5e9"
                  fill="#0ea5e9"
                  fillOpacity={0.2}
                  strokeWidth={2}
                />
              </AreaChart>
            )}
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
