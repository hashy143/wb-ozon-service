import React from 'react';
import {
  Wallet,
  TrendingUp,
  ShoppingBag,
  Boxes,
  Scale,
} from 'lucide-react';

const formatRub = (n) =>
  new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 }).format(n) + ' ₽';

export default function KpiCards({ kpis, thresholds }) {
  const cards = [
    {
      label: 'Выручка',
      value: formatRub(kpis.totalRevenue),
      sub: `Выкупов: ${kpis.totalBuyouts.toLocaleString('ru-RU')} шт из ${kpis.totalOrders.toLocaleString('ru-RU')} заказов`,
      icon: Wallet,
      status: 'neutral',
      formula: 'Выкуплено_шт × Цена_продажи',
    },
    {
      label: 'Прибыль на 1 выкуп',
      value: formatRub(kpis.avgUnitProfit),
      sub: 'Чистая маржа юнит-экономики',
      icon: TrendingUp,
      status: kpis.avgUnitProfit >= 250 ? 'good' : kpis.avgUnitProfit > 0 ? 'warn' : 'bad',
      formula: '(Выручка − Комиссия − Логистика − Себестоимость) / Выкупы',
    },
    {
      label: 'Доля выкупа',
      value: `${kpis.buyoutRate}%`,
      sub: `Возвраты: ${kpis.returnRate}% (${kpis.totalReturns} шт)`,
      icon: ShoppingBag,
      status: kpis.returnRate >= thresholds.max_return_rate_pct ? 'bad' : 'good',
      formula: '(Выкуплено_шт / Заказано_шт) × 100%',
    },
    {
      label: 'Запас на складе',
      value: kpis.avgStockDays === null ? '—' : `${kpis.avgStockDays} дн`,
      sub:
        kpis.outOfStockCount > 0
          ? `Внимание: ${kpis.outOfStockCount} поз. с нулевым остатком`
          : `Порог: ≥ ${thresholds.min_stock_days} дн`,
      icon: Boxes,
      status:
        kpis.outOfStockCount > 0
          ? 'bad'
          : kpis.avgStockDays !== null && kpis.avgStockDays < thresholds.min_stock_days
            ? 'warn'
            : 'good',
      formula: 'Текущий_остаток / Среднесуточные_выкупы_за_7_дней',
    },
    {
      label: 'Индекс цен',
      value: kpis.avgPriceIndex?.toFixed(2) ?? '—',
      sub: `Коридор: ${thresholds.price_index_min} – ${thresholds.price_index_max}`,
      icon: Scale,
      status:
        kpis.avgPriceIndex > thresholds.price_index_max ||
        (kpis.avgPriceIndex !== null && kpis.avgPriceIndex < thresholds.price_index_min)
          ? 'bad'
          : 'good',
      formula: 'Цена_селлера / Цена_конкурента',
    },
  ];

  return (
    <section className="kpi-grid">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <div key={c.label} className={`kpi-card kpi-${c.status}`} title={`Формула: ${c.formula}`}>
            <div className="kpi-top">
              <span className="kpi-label">{c.label}</span>
              <span className="kpi-icon">
                <Icon size={17} />
              </span>
            </div>
            <div className="kpi-value mono">{c.value}</div>
            <div className="kpi-sub">{c.sub}</div>
          </div>
        );
      })}
    </section>
  );
}
