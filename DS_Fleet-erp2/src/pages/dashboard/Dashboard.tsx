import { useEffect, useState, useMemo, useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  DollarSign,
  Route as RouteIcon,
  Gauge,
  Fuel,
  Wrench,
  TrendingUp,
  Percent,
  Plus,
  Send,
  Satellite,
  FileText,
  Activity,
  Calendar,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, PieChart, Pie, Cell } from 'recharts';
import { PageHeader } from '@/components/layout/PageHeader';
import { KpiCard } from '@/components/ui/KpiCard';
import { ChartCard } from '@/components/charts/ChartCard';
import { ChartTooltip } from '@/components/charts/ChartTooltip';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { useAuth } from '@/lib/auth';
import { api } from '@/lib/apiClient';
import { opsApi, type Trip, type TripEvent } from '@/lib/opsApi';
import { masterdataApi, type Vehicle } from '@/lib/masterdataApi';
import { costsApi, type FuelTransaction, type Expense } from '@/lib/costsApi';
import { billingApi, type Invoice } from '@/lib/billingApi';
import {
  analyticsApi,
  type ExecutiveDashboard,
  type KPISummary,
  type PaginatedResponse,
} from '@/lib/analyticsApi';
import { formatCurrency, formatDateTime, getCompanyToday } from '@/lib/utils';
import { formatPeriodLabel } from '@/lib/format';
import { useAutoRefresh } from '@/lib/useAutoRefresh';

interface FinancialPeriod {
  id: string;
  name: string;
  period_name?: string;
  period_no?: number | string;
  fiscal_year?: number | string;
  start_date: string;
  end_date: string;
  is_closed: boolean;
}

const COST_COLORS = ['#1d5b72', '#007080', '#f59e0b', '#dc2626'];

export function Dashboard() {
  const { can, roles } = useAuth();
  const canFinancials = can('billing:read') || can('finance:read') || can('analytics:executive');


  const [periods, setPeriods] = useState<FinancialPeriod[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState<string>('');
  const [execDashboard, setExecDashboard] = useState<ExecutiveDashboard | null>(null);
  const [kpiSummary, setKpiSummary] = useState<KPISummary | null>(null);

  // Live operational data
  const [trips, setTrips] = useState<Trip[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [fuelRecords, setFuelRecords] = useState<FuelTransaction[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [recentEvents, setRecentEvents] = useState<TripEvent[]>([]);
  const [_loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // Load Financial Periods (default to current month)
  useEffect(() => {
    api
      .get<PaginatedResponse<FinancialPeriod> | FinancialPeriod[]>('/platform/financial-periods/')
      .then((res) => {
        const list = Array.isArray(res) ? res : res.results || [];
        setPeriods(list);
        if (list.length > 0) {
          const nowStr = getCompanyToday();
          const currentPeriod = list.find((p) => p.start_date <= nowStr && p.end_date >= nowStr) ||
                                list.find((p) => !p.is_closed) || list[0];
          setSelectedPeriodId(currentPeriod.id);
        }
      })
      .catch(() => {});
  }, []);

  // Load operational dataset & analytics
  const loadDashboardData = useCallback(async () => {
    setLoading(true);
    try {
      const [tripsRes, vehRes, fuelRes, expRes, invRes] = await Promise.allSettled([
        opsApi.trips.list({ page_size: 200 }),
        masterdataApi.vehicles.list({ page_size: 200 }),
        costsApi.fuel.list({ page_size: 200 }),
        costsApi.expenses.list({ page_size: 200 }),
        billingApi.invoices.list({ page_size: 200 }),
      ]);

      const tList = tripsRes.status === 'fulfilled' ? tripsRes.value.results || [] : [];
      const vList = vehRes.status === 'fulfilled' ? (Array.isArray(vehRes.value) ? vehRes.value : vehRes.value.results || []) : [];
      const fVal = fuelRes.status === 'fulfilled' ? fuelRes.value : [];
      const fList = Array.isArray(fVal) ? fVal : fVal.results || [];
      const eVal = expRes.status === 'fulfilled' ? expRes.value : [];
      const eList = Array.isArray(eVal) ? eVal : eVal.results || [];
      const iVal = invRes.status === 'fulfilled' ? invRes.value : [];
      const iList = Array.isArray(iVal) ? iVal : iVal.results || [];

      setTrips(tList);
      setVehicles(vList);
      setFuelRecords(fList);
      setExpenses(eList);
      setInvoices(iList);

      // Load events for the first 5 trips for activity feed
      if (tList.length > 0) {
        try {
          const eventPromises = tList.slice(0, 5).map((t) => opsApi.trips.getEvents(t.id).catch(() => []));
          const eventArrays = await Promise.all(eventPromises);
          const allEvents = eventArrays.flat().sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
          setRecentEvents(allEvents.slice(0, 10));
        } catch {
          // Graceful fallback
        }
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboardData();
  }, [loadDashboardData]);

  // Auto-refresh: 60s background polling, trigger on window focus
  useAutoRefresh({
    onRefresh: () => {
      void loadDashboardData();
      if (selectedPeriodId && (can('analytics:executive') || can('analytics:read'))) {
        analyticsApi.executiveDashboard
          .get({ financial_period_id: selectedPeriodId })
          .then(setExecDashboard)
          .catch(() => setExecDashboard(null));
        analyticsApi.kpiSummary
          .get({ financial_period_id: selectedPeriodId })
          .then(setKpiSummary)
          .catch(() => setKpiSummary(null));
      }
    },
    intervalMs: 60000,
  });

  // Load Executive Dashboard & KPI Summary when period is selected
  useEffect(() => {
    if (!selectedPeriodId) return;

    if (can('analytics:executive') || can('analytics:read')) {
      analyticsApi.executiveDashboard
        .get({ financial_period_id: selectedPeriodId })
        .then(setExecDashboard)
        .catch(() => setExecDashboard(null));
    }

    if (can('analytics:read') || can('analytics:executive')) {
      analyticsApi.kpiSummary
        .get({ financial_period_id: selectedPeriodId })
        .then(setKpiSummary)
        .catch(() => setKpiSummary(null));
    }
  }, [selectedPeriodId, can]);

  // Refresh Analytics trigger
  const handleRefreshAnalytics = async () => {
    if (!selectedPeriodId) return;
    setRefreshing(true);
    try {
      await analyticsApi.refresh({ financial_period_id: selectedPeriodId });
      if (can('analytics:executive') || can('analytics:read')) {
        const ed = await analyticsApi.executiveDashboard.get({ financial_period_id: selectedPeriodId });
        setExecDashboard(ed);
      }
      if (can('analytics:read') || can('analytics:executive')) {
        const ks = await analyticsApi.kpiSummary.get({ financial_period_id: selectedPeriodId });
        setKpiSummary(ks);
      }
      void loadDashboardData();
    } catch {
      // Graceful fallback
    } finally {
      setRefreshing(false);
    }
  };

  // Metrics computation fallback / live combination (Rule 8)
  const stats = useMemo(() => {
    // 1. Revenue
    let totalRevenue = 0;
    if (kpiSummary?.total_revenue != null) {
      totalRevenue = Number(kpiSummary.total_revenue);
    } else if (execDashboard?.revenue != null) {
      totalRevenue = Number(execDashboard.revenue);
    } else {
      totalRevenue = invoices.reduce((acc, inv) => acc + (parseFloat(inv.total_amount) || 0), 0);
    }

    // 2. Active Trips
    const activeTripsCount = trips.filter((t) => ['dispatched', 'started', 'in_transit', 'arrived'].includes(t.status)).length;
    const completedTripsCount = trips.filter((t) => ['delivered', 'return_closed', 'verified', 'financially_closed'].includes(t.status)).length;

    // 3. Active Fleet & Utilization
    const activeVehiclesCount = vehicles.filter((v) => v.current_status === 'assigned' || v.current_status === 'available').length;
    const availableVehiclesCount = vehicles.filter((v) => v.current_status === 'available').length;
    const inTransitTripsCount = trips.filter((t) => ['started', 'in_transit'].includes(t.status)).length;
    const primeMovers = vehicles.filter((v: any) => v.vehicle_type_category === 'prime_mover' || v.category === 'prime_mover' || v.vehicle_type_details?.category === 'prime_mover');
    const trailers = vehicles.filter((v: any) => v.vehicle_type_category === 'trailer' || v.category === 'trailer' || v.vehicle_type_details?.category === 'trailer');
    const primeMoverCount = kpiSummary?.prime_mover_count ?? execDashboard?.prime_mover_count ?? primeMovers.length;
    const trailerCount = kpiSummary?.trailer_count ?? execDashboard?.trailer_count ?? trailers.length;
    let utilizationPct = 0;
    if (kpiSummary?.utilization_pct != null) {
      utilizationPct = Number(kpiSummary.utilization_pct);
    } else if (execDashboard?.vehicle_utilization_pct != null) {
      utilizationPct = Number(execDashboard.vehicle_utilization_pct);
    } else if (vehicles.length > 0) {
      const onTrip = vehicles.filter((v) => v.current_status === 'assigned').length;
      utilizationPct = Number(((onTrip / vehicles.length) * 100).toFixed(1));
    }

    // 4. On-time delivery %
    let onTimeDeliveryPct: number | null = null;
    if (kpiSummary?.on_time_delivery_pct != null) {
      onTimeDeliveryPct = Number(kpiSummary.on_time_delivery_pct);
    } else if (execDashboard?.on_time_delivery_pct != null) {
      onTimeDeliveryPct = Number(execDashboard.on_time_delivery_pct);
    }


    // 5. Cost / KM
    let costPerKm = 0;
    let revenuePerKm = 0;
    if (kpiSummary?.cost_per_km != null) {
      costPerKm = Number(kpiSummary.cost_per_km);
    }
    if (kpiSummary?.revenue_per_km != null) {
      revenuePerKm = Number(kpiSummary.revenue_per_km);
    }

    // Costs
    const totalFuelCost = fuelRecords.reduce((acc, f) => acc + (parseFloat(String(f.total_cost)) || 0), 0);
    const totalExpenseCost = expenses.reduce((acc, e) => acc + (parseFloat(e.amount) || 0), 0);

    return {
      totalRevenue,
      activeTripsCount,
      completedTripsCount,
      totalVehiclesCount: (kpiSummary as any)?.total_vehicles ?? (execDashboard as any)?.total_vehicles ?? (vehicles.length > 0 ? vehicles.length : (primeMoverCount + trailerCount)),
      activeVehiclesCount,
      availableVehiclesCount,
      inTransitTripsCount,
      primeMoverCount,
      trailerCount,
      utilizationPct,
      onTimeDeliveryPct,
      costPerKm,
      revenuePerKm,
      totalFuelCost,
      totalExpenseCost,
    };
  }, [kpiSummary, execDashboard, invoices, trips, vehicles, fuelRecords, expenses]);

  // Cost breakdown chart data
  const financeBreakdown = useMemo(() => {
    const list = [
      { category: 'Fuel', value: stats.totalFuelCost },
      { category: 'Trip Expenses', value: stats.totalExpenseCost },
    ];
    if (execDashboard?.maintenance_cost) {
      list.push({ category: 'Maintenance', value: Number(execDashboard.maintenance_cost) });
    }
    return list.filter((c) => c.value > 0);
  }, [stats, execDashboard]);

  // Trips by status breakdown
  const tripsStatusData = useMemo(() => {
    const counts: Record<string, number> = {};
    trips.forEach((t) => {
      counts[t.status] = (counts[t.status] || 0) + 1;
    });
    return Object.entries(counts).map(([status, count]) => ({
      status: status.replace('_', ' ').toUpperCase(),
      count,
    }));
  }, [trips]);

  if (roles && roles.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Dashboard"
          description="Momentum Logistics System"
          breadcrumbs={[{ label: 'Operations' }, { label: 'Dashboard' }]}
        />
        <Card className="p-12 text-center max-w-xl mx-auto my-12 border-amber-200 bg-amber-50/50">
          <ShieldAlert className="w-12 h-12 text-amber-500 mx-auto mb-4" />
          <h3 className="text-base font-semibold text-slate-900 mb-2">No role assigned</h3>
          <p className="text-sm text-slate-600 mb-4">
            No role assigned – contact your administrator to receive permissions for your account.
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations & Executive Dashboard"
        description="Comprehensive real-time telemetry, trip throughput, financial performance, and fleet health."
        breadcrumbs={[{ label: 'Operations' }, { label: 'Dashboard' }]}
        actions={
          <div className="flex items-center gap-2">
            {periods.length > 0 && (
              <div className="flex items-center gap-1.5 bg-white border border-slate-200 rounded-lg px-2.5 py-1 text-xs">
                <Calendar className="w-3.5 h-3.5 text-slate-500" />
                <select
                  value={selectedPeriodId}
                  onChange={(e) => setSelectedPeriodId(e.target.value)}
                  className="bg-transparent font-medium text-slate-800 focus:outline-hidden text-xs"
                >
                  {periods.map((p) => (
                    <option key={p.id} value={p.id}>
                      {formatPeriodLabel(p)} {!p.is_closed ? '(Active)' : '(Closed)'}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {can('analytics:configure') && (
              <Button
                variant="outline"
                size="sm"
                icon={RefreshCw}
                loading={refreshing}
                onClick={handleRefreshAnalytics}
              >
                Refresh KPIs
              </Button>
            )}
          </div>
        }
      />

      {/* QUICK ACTION WORKFLOW BUTTONS */}
      <Card className="p-3 bg-gradient-to-r from-brand-900 to-brand-950 text-white shadow-sm border-brand-800">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-brand-300" />
            <span className="text-xs font-semibold uppercase tracking-wider text-brand-200">
              Quick Action Workflows
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {can('rrr:write') && (
              <Link to="/app/rrr/new">
                <Button size="sm" variant="primary" icon={Plus} className="bg-brand-500 hover:bg-brand-400 text-white border-0 text-xs">
                  New RRR Order
                </Button>
              </Link>
            )}
            {can('dispatch:write') && (
              <Link to="/app/dispatch">
                <Button size="sm" variant="outline" icon={Send} className="text-white border-brand-700 hover:bg-brand-800 text-xs">
                  Dispatch Center
                </Button>
              </Link>
            )}
            {can('tracking:read') && (
              <Link to="/app/fleet/tracking">
                <Button size="sm" variant="outline" icon={Satellite} className="text-white border-brand-700 hover:bg-brand-800 text-xs">
                  Live Tracking
                </Button>
              </Link>
            )}
            {can('billing:read') && (
              <Link to="/app/finance/invoices">
                <Button size="sm" variant="outline" icon={FileText} className="text-white border-brand-700 hover:bg-brand-800 text-xs">
                  Invoices & Billing
                </Button>
              </Link>
            )}
            {can('fuel:create') && (
              <Link to="/app/finance/fuel">
                <Button size="sm" variant="outline" icon={Fuel} className="text-white border-brand-700 hover:bg-brand-800 text-xs">
                  Log Fuel Entry
                </Button>
              </Link>
            )}
            {can('maintenance:write') && (
              <Link to="/app/maintenance">
                <Button size="sm" variant="outline" icon={Wrench} className="text-white border-brand-700 hover:bg-brand-800 text-xs">
                  Maintenance Jobs
                </Button>
              </Link>
            )}
          </div>
        </div>
      </Card>

      {/* PRIMARY KPI SUMMARY CARDS */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {canFinancials ? (
          <KpiCard
            index={0}
            label="Total Revenue"
            value={stats.totalRevenue}
            format={(n) => formatCurrency(n, { compact: true })}
            exactTooltip={formatCurrency(stats.totalRevenue)}
            icon={DollarSign}
            accent="brand"
          />
        ) : (
          <KpiCard
            index={0}
            label="Total Trips"
            value={trips.length}
            icon={RouteIcon}
            accent="brand"
          />
        )}
        <KpiCard
          index={1}
          label="Active Trips"
          value={stats.activeTripsCount}
          icon={RouteIcon}
          accent="sky"
        />
        <KpiCard
          index={2}
          label="Fleet Utilization"
          value={stats.utilizationPct}
          format={(n) => `${n.toFixed(1)}%`}
          icon={Gauge}
          accent="teal"
        />
        <KpiCard
          index={3}
          label="On-Time Delivery"
          value={stats.onTimeDeliveryPct != null ? stats.onTimeDeliveryPct : 0}
          format={(n) => (stats.onTimeDeliveryPct != null ? `${n.toFixed(1)}%` : '—')}
          icon={Percent}
          accent="emerald"
        />
      </div>

      {/* SECONDARY ROW OF KPIS */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Card className="p-3.5 bg-white">
          <span className="text-[11px] text-slate-500 font-medium block">Total Vehicles</span>
          <div className="flex items-baseline justify-between mt-1">
            <span className="text-lg font-bold text-slate-900 font-display">{stats.totalVehiclesCount}</span>
            <span className="text-xs text-slate-500 font-medium">
              {stats.primeMoverCount} Prime · {stats.trailerCount} Trailer
            </span>
          </div>
        </Card>
        <Card className="p-3.5 bg-white">
          <span className="text-[11px] text-slate-500 font-medium block">Completed Trips</span>
          <div className="flex items-baseline justify-between mt-1">
            <span className="text-lg font-bold text-slate-900 font-display">{stats.completedTripsCount}</span>
            <span className="text-xs text-brand-600 font-semibold">{trips.length} Total</span>
          </div>
        </Card>
        {canFinancials ? (
          <>
            <Card className="p-3.5 bg-white">
              <span className="text-[11px] text-slate-500 font-medium block">Cost per KM</span>
              <div className="flex items-baseline justify-between mt-1">
                <span className="text-lg font-bold text-slate-900 font-mono">
                  {stats.costPerKm ? `${formatCurrency(stats.costPerKm)}/km` : '—'}
                </span>
                <span className="text-xs text-slate-400">Operating</span>
              </div>
            </Card>
            <Card className="p-3.5 bg-white">
              <span className="text-[11px] text-slate-500 font-medium block">Revenue per KM</span>
              <div className="flex items-baseline justify-between mt-1">
                <span className="text-lg font-bold text-emerald-700 font-mono">
                  {stats.revenuePerKm ? `${formatCurrency(stats.revenuePerKm)}/km` : '—'}
                </span>
                <span className="text-xs text-emerald-600 font-semibold">Yield</span>
              </div>
            </Card>
          </>
        ) : (
          <>
            <Card className="p-3.5 bg-white">
              <span className="text-[11px] text-slate-500 font-medium block">Available Vehicles</span>
              <div className="flex items-baseline justify-between mt-1">
                <span className="text-lg font-bold text-slate-900 font-mono">{stats.availableVehiclesCount}</span>
                <span className="text-xs text-teal-600 font-medium">Ready</span>
              </div>
            </Card>
            <Card className="p-3.5 bg-white">
              <span className="text-[11px] text-slate-500 font-medium block">In-Transit Trips</span>
              <div className="flex items-baseline justify-between mt-1">
                <span className="text-lg font-bold text-sky-700 font-mono">{stats.inTransitTripsCount}</span>
                <span className="text-xs text-sky-600 font-semibold">On Road</span>
              </div>
            </Card>
          </>
        )}
      </div>


      {/* CHARTS SECTION */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Trips Status Breakdown */}
        <ChartCard
          title="Trip Progression Status"
          subtitle="Real-time distribution across active and completed trips"
          className={canFinancials ? "lg:col-span-2" : "lg:col-span-3"}
        >
          {tripsStatusData.length === 0 ? (
            <p className="py-12 text-center text-sm text-slate-400">No trips recorded in this period.</p>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={tripsStatusData} margin={{ left: -10, right: 10, top: 10 }}>
                <XAxis dataKey="status" tick={{ fontSize: 10, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} allowDecimals={false} />
                <Tooltip cursor={{ fill: '#f8fafc' }} content={<ChartTooltip formatter={(v) => [String(v), 'Trips']} />} />
                <Bar dataKey="count" fill="#003848" radius={[4, 4, 0, 0]} barSize={26} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>

        {/* Cost Breakdown (Guarded behind financials) */}
        {canFinancials && (
          <ChartCard title="Direct Operating Costs" subtitle="Fuel, expenses, and maintenance allocation">
            {financeBreakdown.length === 0 ? (
              <p className="py-12 text-center text-sm text-slate-400">No cost records logged yet.</p>
            ) : (
              <>
                <ResponsiveContainer width="100%" height={170}>
                  <PieChart>
                    <Pie
                      data={financeBreakdown}
                      dataKey="value"
                      nameKey="category"
                      innerRadius={42}
                      outerRadius={70}
                      paddingAngle={3}
                      strokeWidth={0}
                    >
                      {financeBreakdown.map((c, i) => (
                        <Cell key={c.category} fill={COST_COLORS[i % COST_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip content={<ChartTooltip formatter={(v, n) => [formatCurrency(Number(v)), n]} />} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="mt-2 space-y-1">
                  {financeBreakdown.map((c, i) => (
                    <div key={c.category} className="flex items-center justify-between text-xs text-slate-600">
                      <div className="flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: COST_COLORS[i % COST_COLORS.length] }} />
                        <span>{c.category}</span>
                      </div>
                      <span className="font-semibold font-mono text-slate-900">{formatCurrency(c.value)}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </ChartCard>
        )}
      </div>

      {/* RECENT OPERATIONAL ACTIVITY FEED */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className={canFinancials ? "lg:col-span-2" : "lg:col-span-3"}>
          <Card className="p-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-3">
              <div className="flex items-center gap-2">
                <RouteIcon className="w-4 h-4 text-brand-700" />
                <h3 className="text-sm font-semibold text-slate-900">Recent Trip Events Activity Feed</h3>
              </div>
              <Link to="/app/trips" className="text-xs text-brand-600 hover:text-brand-800 font-medium">
                View All Trips →
              </Link>
            </div>

            {recentEvents.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-400">
                No recent trip progression events logged.
              </p>
            ) : (
              <div className="divide-y divide-slate-100 text-xs">
                {recentEvents.map((evt) => (
                  <div key={evt.id} className="py-2.5 flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <span className="w-2 h-2 rounded-full bg-brand-500" />
                      <div>
                        <span className="font-semibold text-slate-900 capitalize">
                          {evt.event_type.replace('_', ' ')}
                        </span>
                        {evt.to_status && (
                          <p className="text-slate-500 text-[11px] mt-0.5">
                            Status changed to {evt.to_status}
                          </p>
                        )}
                      </div>
                    </div>
                    <span className="text-slate-400 font-mono text-[11px]">
                      {formatDateTime(evt.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        {/* Top 5 Customers Profitability (Guarded behind financials) */}
        {canFinancials && (
          <div className="lg:col-span-1">
            <Card className="p-4 h-full">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-3">
                <div className="flex items-center gap-2">
                  <TrendingUp className="w-4 h-4 text-emerald-600" />
                  <h3 className="text-sm font-semibold text-slate-900">Top Performing Accounts</h3>
                </div>
                <Link to="/app/customers" className="text-xs text-brand-600 hover:text-brand-800 font-medium">
                  Customers →
                </Link>
              </div>

              {execDashboard?.top_5_customers_by_profit && execDashboard.top_5_customers_by_profit.length > 0 ? (
                <div className="divide-y divide-slate-100 text-xs">
                  {execDashboard.top_5_customers_by_profit.map((c: any, idx: number) => (
                    <div key={idx} className="py-2.5 flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-400 w-4">{idx + 1}.</span>
                        <span className="font-semibold text-slate-900">{c.customer_name || 'Customer'}</span>
                      </div>
                      <span className="font-bold text-emerald-600 font-mono">
                        {formatCurrency(Number(c.profit || 0))}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-6 text-center text-xs text-slate-400">
                  Performance rankings update automatically when monthly billing is finalized.
                </div>
              )}
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}
