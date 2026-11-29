import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  BarChart3,
  DollarSign,
  Gauge,
  TrendingUp,
  Download,
  RefreshCw,
  ArrowUpDown,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import { PageHeader } from '@/components/layout/PageHeader';
import { KpiCard } from '@/components/ui/KpiCard';
import { ChartCard } from '@/components/charts/ChartCard';
import { ChartTooltip } from '@/components/charts/ChartTooltip';
import { Select } from '@/components/ui/Field';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { analyticsApi, type VehiclePnLRow } from '@/lib/analyticsApi';
import { costsApi, type FinancialPeriod } from '@/lib/costsApi';
import { formatCurrency, formatNumber } from '@/lib/utils';
import { formatPeriodLabel } from '@/lib/format';
import { getAppSettings } from '@/lib/settings';
import { downloadCSV } from '@/lib/csvExport';
import { useToast } from '@/components/ui/Toast';

const COST_COLORS = ['#1d5b72', '#007080', '#f59e0b', '#7c3aed', '#0284c7', '#64748b'];

type SortOption = 'margin_desc' | 'margin_asc' | 'revenue_desc' | 'cost_desc';

export function VehiclePnlPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { currencyCode } = getAppSettings();

  const [periods, setPeriods] = useState<FinancialPeriod[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState<string>('');
  const [rows, setRows] = useState<VehiclePnLRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filterVehicleId, setFilterVehicleId] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<'all' | 'prime_mover' | 'trailer'>('all');
  const [sortBy, setSortBy] = useState<SortOption>('margin_desc');

  // 1. Fetch available financial periods
  useEffect(() => {
    costsApi.financialPeriods
      .list({ page_size: 50 })
      .then((res) => {
        const items = Array.isArray(res) ? res : res.results || [];
        setPeriods(items);
        if (items.length > 0) {
          const active = items.find((p) => p.status === 'open') || items[0];
          setSelectedPeriodId(active.id);
        }
      })
      .catch((err) => {
        console.error('Failed to load financial periods:', err);
      });
  }, []);

  // 2. Fetch Vehicle P&L rows when period changes
  const fetchPnL = useCallback(async () => {
    if (!selectedPeriodId) return;
    setLoading(true);
    try {
      const data = await analyticsApi.vehiclePnL.get({
        financial_period_id: selectedPeriodId,
      });
      setRows(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load vehicle P&L:', err);
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [selectedPeriodId]);

  useEffect(() => {
    if (selectedPeriodId) {
      fetchPnL();
    }
  }, [selectedPeriodId, fetchPnL]);

  // Handle recalculate / refresh analytics
  async function handleRefreshAnalytics() {
    if (!selectedPeriodId) return;
    setRefreshing(true);
    try {
      await analyticsApi.refresh({ financial_period_id: selectedPeriodId });
      toast({
        type: 'success',
        title: 'Analytics Refreshed',
        description: 'Vehicle P&L and operational metrics have been recomputed.',
      });
      await fetchPnL();
    } catch (err: unknown) {
      toast({
        type: 'error',
        title: 'Refresh Failed',
        description: err instanceof Error ? err.message : 'Could not refresh analytics.',
      });
    } finally {
      setRefreshing(false);
    }
  }

  // Filter & sort
  const displayed = useMemo(() => {
    let result = [...rows];
    if (categoryFilter === 'prime_mover') {
      result = result.filter((r) => r.vehicle_category !== 'trailer' && r.vehicle_category !== 'container');
    } else if (categoryFilter === 'trailer') {
      result = result.filter((r) => r.vehicle_category === 'trailer' || r.vehicle_category === 'container');
    }
    if (filterVehicleId) {
      result = result.filter((r) => r.vehicle_id === filterVehicleId);
    }

    result.sort((a, b) => {
      const marginA = Number(a.gross_margin_pct ?? 0);
      const marginB = Number(b.gross_margin_pct ?? 0);
      const revA = Number(a.total_revenue ?? 0);
      const revB = Number(b.total_revenue ?? 0);
      const costA = Number(a.total_cost ?? 0);
      const costB = Number(b.total_cost ?? 0);

      switch (sortBy) {
        case 'margin_desc':
          return marginB - marginA;
        case 'margin_asc':
          return marginA - marginB;
        case 'revenue_desc':
          return revB - revA;
        case 'cost_desc':
          return costB - costA;
        default:
          return 0;
      }
    });

    return result;
  }, [rows, filterVehicleId, sortBy]);

  // Aggregate KPI summary based on filtered rows (Rule 8)
  const fleetTotals = useMemo(() => {
    const revenue = displayed.reduce((s, p) => s + Number(p.total_revenue ?? 0), 0);
    const cost = displayed.reduce((s, p) => s + Number(p.total_cost ?? 0), 0);
    const profit = revenue - cost;
    const margin = revenue > 0 ? (profit / revenue) * 100 : 0;
    const kmDriven = displayed.reduce((s, p) => s + Number(p.km_driven ?? 0), 0);
    const trips = displayed.reduce((s, p) => s + Number(p.trip_count ?? 0), 0);
    const fuelCost = displayed.reduce((s, p) => s + Number(p.fuel_cost ?? 0), 0);
    const driverCost = displayed.reduce((s, p) => s + Number(p.driver_cost ?? 0), 0);
    const maintCost = displayed.reduce((s, p) => s + Number(p.maintenance_cost ?? 0) + Number(p.repair_cost ?? 0), 0);
    const tyreCost = displayed.reduce((s, p) => s + Number(p.tyre_cost ?? 0), 0);
    const partsCost = displayed.reduce((s, p) => s + Number(p.parts_cost ?? 0), 0);
    const tollCost = displayed.reduce((s, p) => s + Number(p.toll_cost ?? 0), 0);
    const otherCost = displayed.reduce((s, p) => s + Number(p.other_operating_cost ?? 0) + Number(p.driver_cost ?? 0) + Number(p.allocated_overheads ?? 0), 0);

    return {
      revenue,
      cost,
      profit,
      margin,
      kmDriven,
      trips,
      fuelCost,
      driverCost,
      maintCost,
      tyreCost,
      partsCost,
      tollCost,
      otherCost,
    };
  }, [displayed]);

  // Chart data: Top 10 by Profit
  const topProfitChartData = useMemo(() => {
    return [...displayed]
      .sort((a, b) => Number(b.gross_margin ?? 0) - Number(a.gross_margin ?? 0))
      .slice(0, 10)
      .map((p) => ({
        unit: p.unit_no || p.registration_no || 'Vehicle',
        profit: Number(p.gross_margin ?? 0),
        revenue: Number(p.total_revenue ?? 0),
      }));
  }, [displayed]);

  // Pie chart cost breakdown
  const costBreakdownData = useMemo(() => {
    return [
      { category: 'Fuel', value: fleetTotals.fuelCost },
      { category: 'Maintenance', value: fleetTotals.maintCost },
      { category: 'Parts', value: fleetTotals.partsCost },
      { category: 'Tyres', value: fleetTotals.tyreCost },
      { category: 'Tolls', value: fleetTotals.tollCost },
      { category: 'Driver', value: fleetTotals.driverCost },
      { category: 'Other & Overhead', value: fleetTotals.otherCost },
    ].filter((item) => item.value > 0);
  }, [fleetTotals]);

  // CSV Export handler
  function handleExportCSV() {
    const { currencyCode } = getAppSettings();
    const headers = [
      'Unit No',
      'Registration No',
      'Trips',
      'Km Driven',
      `Trip Revenue (${currencyCode})`,
      `Total Revenue (${currencyCode})`,
      `Fuel Cost (${currencyCode})`,
      `Maintenance Cost (${currencyCode})`,
      `Parts Cost (${currencyCode})`,
      `Tyres Cost (${currencyCode})`,
      `Tolls Cost (${currencyCode})`,
      `Driver Cost (${currencyCode})`,
      `Other / Overhead (${currencyCode})`,
      `Total Cost (${currencyCode})`,
      `Gross Profit (${currencyCode})`,
      'Gross Margin (%)',
      `Revenue / Km (${currencyCode})`,
      `Cost / Km (${currencyCode})`,
    ];

    const exportRows = displayed.map((r) => [
      r.unit_no,
      r.registration_no,
      r.trip_count,
      Number(r.km_driven ?? 0).toFixed(1),
      Number(r.trip_revenue ?? 0).toFixed(2),
      Number(r.total_revenue ?? 0).toFixed(2),
      Number(r.fuel_cost ?? 0).toFixed(2),
      (Number(r.maintenance_cost ?? 0) + Number(r.repair_cost ?? 0)).toFixed(2),
      Number(r.parts_cost ?? 0).toFixed(2),
      Number(r.tyre_cost ?? 0).toFixed(2),
      Number(r.toll_cost ?? 0).toFixed(2),
      Number(r.driver_cost ?? 0).toFixed(2),
      (Number(r.other_operating_cost ?? 0) + Number(r.allocated_overheads ?? 0)).toFixed(2),
      Number(r.total_cost ?? 0).toFixed(2),
      Number(r.gross_margin ?? 0).toFixed(2),
      r.gross_margin_pct != null ? `${Number(r.gross_margin_pct).toFixed(1)}%` : '0%',
      r.revenue_per_km != null ? Number(r.revenue_per_km).toFixed(2) : '',
      r.cost_per_km != null ? Number(r.cost_per_km).toFixed(2) : '',
    ]);

    const activePeriod = periods.find((p) => p.id === selectedPeriodId);
    const periodName = activePeriod?.name ? activePeriod.name.replace(/\s+/g, '_') : 'period';
    downloadCSV(`vehicle_pnl_${periodName}`, headers, exportRows);
  }

  // Table columns
  const columns: Column<VehiclePnLRow>[] = [
    {
      key: 'vehicle',
      header: 'Vehicle',
      nowrap: true,
      render: (p) => (
        <div className="flex flex-col whitespace-nowrap font-mono">
          <Link
            to={`/app/fleet/vehicles/${p.vehicle_id}`}
            onClick={(e) => e.stopPropagation()}
            className="font-semibold text-brand-800 hover:text-brand-950 hover:underline whitespace-nowrap"
          >
            {p.unit_no || 'Unit'}
          </Link>
          <span className="text-[11px] text-slate-500 whitespace-nowrap">{p.registration_no}</span>
        </div>
      ),
    },
    {
      key: 'trips',
      header: 'Trips',
      align: 'right',
      render: (p) => <span className="font-medium text-slate-700">{p.trip_count}</span>,
    },
    {
      key: 'km',
      header: 'Distance',
      align: 'right',
      render: (p) => (
        <span className="text-slate-600">
          {formatNumber(Number(p.km_driven ?? 0))} km
        </span>
      ),
    },
    {
      key: 'revenue',
      header: 'Revenue',
      align: 'right',
      render: (p) => (
        <span className="font-semibold text-brand-900">
          {formatCurrency(Number(p.total_revenue ?? 0))}
        </span>
      ),
    },
    {
      key: 'fuel',
      header: 'Fuel Cost',
      align: 'right',
      render: (p) => (
        <span className="text-slate-500">
          {formatCurrency(Number(p.fuel_cost ?? 0))}
        </span>
      ),
    },
    {
      key: 'maint',
      header: 'Maint Cost',
      align: 'right',
      render: (p) => {
        const maint = Number(p.maintenance_cost ?? 0) + Number(p.repair_cost ?? 0);
        return (
          <span className="text-slate-500">
            {formatCurrency(maint)}
          </span>
        );
      },
    },
    {
      key: 'parts',
      header: 'Parts Cost',
      align: 'right',
      render: (p) => (
        <span className="text-slate-500">
          {formatCurrency(Number(p.parts_cost ?? 0))}
        </span>
      ),
    },
    {
      key: 'tyres',
      header: 'Tyres Cost',
      align: 'right',
      render: (p) => (
        <span className="text-slate-500">
          {formatCurrency(Number(p.tyre_cost ?? 0))}
        </span>
      ),
    },
    {
      key: 'tolls',
      header: 'Tolls Cost',
      align: 'right',
      render: (p) => (
        <span className="text-slate-500">
          {formatCurrency(Number(p.toll_cost ?? 0))}
        </span>
      ),
    },
    {
      key: 'other',
      header: 'Other / Exp',
      align: 'right',
      render: (p) => {
        const other = Number(p.other_operating_cost ?? 0) + Number(p.driver_cost ?? 0) + Number(p.allocated_overheads ?? 0);
        return (
          <span className="text-slate-500">
            {formatCurrency(other)}
          </span>
        );
      },
    },
    {
      key: 'cost',
      header: 'Total Cost',
      align: 'right',
      render: (p) => (
        <span className="font-medium text-slate-700">
          {formatCurrency(Number(p.total_cost ?? 0))}
        </span>
      ),
    },
    {
      key: 'profit',
      header: 'Gross Profit',
      align: 'right',
      render: (p) => {
        const profit = Number(p.gross_margin ?? 0);
        return (
          <span
            className={`font-semibold ${
              profit >= 0 ? 'text-emerald-600' : 'text-rose-600'
            }`}
          >
            {formatCurrency(profit)}
          </span>
        );
      },
    },
    {
      key: 'margin_pct',
      header: 'Margin %',
      align: 'right',
      render: (p) => {
        const rev = Number(p.total_revenue ?? 0);
        if (rev === 0 || p.gross_margin_pct == null) {
          return <span className="text-slate-400">—</span>;
        }
        const margin = Number(p.gross_margin_pct);
        const tone = margin >= 20 ? 'success' : margin >= 0 ? 'info' : 'danger';
        return <Badge tone={tone}>{margin.toFixed(1)}%</Badge>;
      },
    },
    {
      key: 'rev_km',
      header: 'Rev / Km',
      align: 'right',
      render: (p) => (
        <span className="text-xs text-slate-500">
          {p.revenue_per_km != null ? formatCurrency(Number(p.revenue_per_km)) : '—'}
        </span>
      ),
    },
    {
      key: 'cost_km',
      header: 'Cost / Km',
      align: 'right',
      render: (p) => (
        <span className="text-xs text-slate-500">
          {p.cost_per_km != null ? formatCurrency(Number(p.cost_per_km)) : '—'}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Vehicle P&L"
        description="Comprehensive vehicle-level profitability analysis computed from trips, fuel, maintenance, driver allocations, and direct costs."
        breadcrumbs={[{ label: 'Finance' }, { label: 'Vehicle P&L' }]}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {periods.length > 0 && (
              <Select
                value={selectedPeriodId}
                onChange={(e) => setSelectedPeriodId(e.target.value)}
                options={periods.map((p) => ({
                  label: formatPeriodLabel(p),
                  value: p.id,
                }))}
                className="w-72 sm:w-80 min-w-[280px]"
              />
            )}
            <Button
              variant="secondary"
              icon={RefreshCw}
              loading={refreshing}
              onClick={handleRefreshAnalytics}
              title="Recalculate period analytics"
            >
              Recalculate
            </Button>
            <Button
              variant="secondary"
              icon={Download}
              onClick={handleExportCSV}
              disabled={displayed.length === 0}
            >
              Export CSV
            </Button>
          </div>
        }
      />

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          index={0}
          label="Total Fleet Revenue"
          value={fleetTotals.revenue}
          format={(n) => formatCurrency(n)}
          icon={DollarSign}
          accent="brand"
        />
        <KpiCard
          index={1}
          label="Total Fleet Cost"
          value={fleetTotals.cost}
          format={(n) => formatCurrency(n)}
          icon={Gauge}
          accent="teal"
        />
        <KpiCard
          index={2}
          label="Gross Profit"
          value={fleetTotals.profit}
          format={(n) => formatCurrency(n)}
          icon={TrendingUp}
          accent={fleetTotals.profit >= 0 ? 'emerald' : 'brand'}
        />
        <KpiCard
          index={3}
          label="Fleet Margin"
          value={fleetTotals.margin ?? 0}
          format={(n) => (fleetTotals.revenue > 0 ? `${n.toFixed(1)}%` : '—')}
          icon={BarChart3}
          accent="sky"
        />
      </div>

      {/* Charts Section */}
      {!loading && displayed.length > 0 && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <ChartCard
            title="Top Vehicles by Gross Profit"
            subtitle={`Top 10 vehicles by net operating contribution (${currencyCode})`}
            className="lg:col-span-2"
          >
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={topProfitChartData} margin={{ left: -8, right: 8, top: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eef1f6" vertical={false} />
                <XAxis
                  dataKey="unit"
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v) => formatCurrency(v, { compact: true })}
                  width={65}
                />
                <Tooltip
                  cursor={{ fill: '#f8fafc' }}
                  content={<ChartTooltip formatter={(v) => [formatCurrency(Number(v)), 'Profit']} />}
                />
                <Bar dataKey="profit" radius={[6, 6, 0, 0]} fill="#1d5b72" barSize={28} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title="Operating Cost Breakdown" subtitle="Distribution across direct expense categories">
            {costBreakdownData.length === 0 ? (
              <p className="py-12 text-center text-xs text-slate-400">No cost data for this period.</p>
            ) : (
              <>
                <ResponsiveContainer width="100%" height={200}>
                  <PieChart>
                    <Pie
                      data={costBreakdownData}
                      dataKey="value"
                      nameKey="category"
                      innerRadius={44}
                      outerRadius={74}
                      paddingAngle={2}
                      strokeWidth={0}
                    >
                      {costBreakdownData.map((c, i) => (
                        <Cell
                          key={c.category}
                          fill={COST_COLORS[i % COST_COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      content={
                        <ChartTooltip
                          formatter={(v, n) => [formatCurrency(Number(v)), String(n)]}
                        />
                      }
                    />
                  </PieChart>
                </ResponsiveContainer>
                <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5">
                  {costBreakdownData.map((c, i) => (
                    <div
                      key={c.category}
                      className="flex items-center gap-1.5 text-[11px] text-slate-500"
                    >
                      <span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{
                          backgroundColor: COST_COLORS[i % COST_COLORS.length],
                        }}
                      />
                      <span className="truncate">{c.category}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </ChartCard>
        </div>
      )}

      {/* Main Detail Table Card */}
      <Card>
        <div className="flex flex-col gap-4 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="font-display text-[15px] font-semibold text-brand-950">
              Vehicle P&L Statement
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Showing {displayed.length} vehicle{displayed.length !== 1 ? 's' : ''} for the selected period
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setCategoryFilter('all')}
                className={`rounded px-2.5 py-1 font-medium transition-colors ${categoryFilter === 'all' ? 'bg-white text-brand-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'}`}
              >
                All
              </button>
              <button
                type="button"
                onClick={() => setCategoryFilter('prime_mover')}
                className={`rounded px-2.5 py-1 font-medium transition-colors ${categoryFilter === 'prime_mover' ? 'bg-white text-brand-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'}`}
              >
                Prime Movers
              </button>
              <button
                type="button"
                onClick={() => setCategoryFilter('trailer')}
                className={`rounded px-2.5 py-1 font-medium transition-colors ${categoryFilter === 'trailer' ? 'bg-white text-brand-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'}`}
              >
                Trailers
              </button>
            </div>

            <Select
              value={filterVehicleId}
              onChange={(e) => setFilterVehicleId(e.target.value)}
              options={rows.map((v) => ({
                label: `${v.unit_no} (${v.registration_no})`,
                value: v.vehicle_id,
              }))}
              placeholder="All Vehicles"
              className="w-48"
            />

            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <ArrowUpDown size={14} className="text-slate-400" />
              <Select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortOption)}
                options={[
                  { label: 'Highest Margin %', value: 'margin_desc' },
                  { label: 'Lowest Margin %', value: 'margin_asc' },
                  { label: 'Highest Revenue', value: 'revenue_desc' },
                  { label: 'Highest Cost', value: 'cost_desc' },
                ]}
                className="w-44"
              />
            </div>
          </div>
        </div>

        <DataTable
          columns={columns}
          data={displayed}
          keyField={(p) => p.vehicle_id}
          onRowClick={(p) => navigate(`/app/fleet/vehicles/${p.vehicle_id}`)}
          loading={loading}
          pageSize={15}
          emptyTitle="No Vehicle P&L Data"
          emptyDescription="No vehicle financial metrics recorded for this financial period yet."
        />
      </Card>
    </div>
  );
}
