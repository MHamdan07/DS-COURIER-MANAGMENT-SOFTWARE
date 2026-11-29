import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  TrendingUp,
  BarChart3,
  Users,
  Target as TargetIcon,
  Plus,
  Trash2,
  Truck,
  MapPin,
  Briefcase,
  RefreshCw,
} from 'lucide-react';

import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Cell,
} from 'recharts';
import { PageHeader } from '@/components/layout/PageHeader';
import { KpiCard } from '@/components/ui/KpiCard';
import { ChartCard } from '@/components/charts/ChartCard';
import { ChartTooltip } from '@/components/charts/ChartTooltip';
import { Select, Input, Field } from '@/components/ui/Field';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { Modal } from '@/components/ui/Modal';
import { DataTable, type Column } from '@/components/ui/DataTable';
import {
  analyticsApi,
  type CompareEntitiesRow,
  type ComparePeriodsResponse,
  type ActualVsTargetRow,
  type Target,
  type KPIDefinition,
} from '@/lib/analyticsApi';
import { costsApi, type FinancialPeriod } from '@/lib/costsApi';
import { formatCurrency, formatNumber } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import { useToast } from '@/components/ui/Toast';

const BAR_COLORS = ['#1d5b72', '#007080', '#0284c7', '#0d9488', '#f59e0b', '#7c3aed', '#64748b'];

export function AnalyticsPage() {
  const { user } = useAuth();
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<string>('rankings');
  const [periods, setPeriods] = useState<FinancialPeriod[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState<string>('');
  const [kpiDefs, setKpiDefs] = useState<KPIDefinition[]>([]);

  // Tab 1: Rankings State
  const [entityType, setEntityType] = useState<'driver' | 'customer' | 'vehicle' | 'route'>('driver');
  const [rankingKpi, setRankingKpi] = useState<string>('trips');
  const [entityRows, setEntityRows] = useState<CompareEntitiesRow[]>([]);
  const [loadingEntities, setLoadingEntities] = useState(false);

  // Tab 2: Period Comparison State
  const [periodA, setPeriodA] = useState<string>('');
  const [periodB, setPeriodB] = useState<string>('');
  const [comparisonKpi, setComparisonKpi] = useState<string>('revenue');
  const [comparisonResult, setComparisonResult] = useState<ComparePeriodsResponse | null>(null);
  const [_loadingComparison, setLoadingComparison] = useState(false);

  // Tab 3: Actual vs Target State
  const [actualVsTargetRows, setActualVsTargetRows] = useState<ActualVsTargetRow[]>([]);
  const [loadingActuals, setLoadingActuals] = useState(false);

  // Tab 4: Targets Management State
  const [targets, setTargets] = useState<Target[]>([]);
  const [loadingTargets, setLoadingTargets] = useState(false);
  const [targetModalOpen, setTargetModalOpen] = useState(false);
  const [editingTarget, setEditingTarget] = useState<Target | null>(null);
  const [targetForm, setTargetForm] = useState<{
    kpi_definition: string;
    scope_type: 'company' | 'branch' | 'vehicle' | 'route' | 'driver' | 'customer';
    scope_id: string;
    financial_period: string;
    target_value: string;
  }>({
    kpi_definition: '',
    scope_type: 'company',
    scope_id: '',
    financial_period: '',
    target_value: '',
  });

  const companyId = user?.companies[0]?.id || '';

  // 1. Initial Load: Financial Periods & KPI Definitions
  useEffect(() => {
    costsApi.financialPeriods.list({ page_size: 50 }).then((res) => {
      const items = Array.isArray(res) ? res : res.results || [];
      setPeriods(items);
      if (items.length > 0) {
        const active = items.find((p) => p.status === 'open') || items[0];
        setSelectedPeriodId(active.id);
        setPeriodA(items[0].id);
        if (items.length > 1) {
          setPeriodB(items[1].id);
        } else {
          setPeriodB(items[0].id);
        }
      }
    });

    analyticsApi.kpiDefinitions.list().then((res) => {
      const items = Array.isArray(res) ? res : res.results || [];
      setKpiDefs(items);
    });
  }, []);

  // 2. Fetch Entity Rankings
  const fetchEntityRankings = useCallback(async () => {
    if (!selectedPeriodId) return;
    setLoadingEntities(true);
    try {
      const data = await analyticsApi.compareEntities.get({
        financial_period_id: selectedPeriodId,
        entity_type: entityType,
        kpi_code: rankingKpi,
      });
      setEntityRows(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load entity rankings:', err);
      setEntityRows([]);
    } finally {
      setLoadingEntities(false);
    }
  }, [selectedPeriodId, entityType, rankingKpi]);

  useEffect(() => {
    if (selectedPeriodId && activeTab === 'rankings') {
      fetchEntityRankings();
    }
  }, [selectedPeriodId, entityType, rankingKpi, activeTab, fetchEntityRankings]);

  // 3. Fetch Period Comparison
  const fetchPeriodComparison = useCallback(async () => {
    if (!periodA || !periodB || !comparisonKpi) return;
    setLoadingComparison(true);
    try {
      const result = await analyticsApi.comparePeriods.get({
        kpi_code: comparisonKpi,
        period_a_id: periodA,
        period_b_id: periodB,
        scope_type: 'company',
      });
      setComparisonResult(result);
    } catch (err) {
      console.error('Failed to compare periods:', err);
      setComparisonResult(null);
    } finally {
      setLoadingComparison(false);
    }
  }, [periodA, periodB, comparisonKpi]);

  useEffect(() => {
    if (periodA && periodB && activeTab === 'comparison') {
      fetchPeriodComparison();
    }
  }, [periodA, periodB, comparisonKpi, activeTab, fetchPeriodComparison]);

  // 4. Fetch Actual vs Target
  const fetchActualVsTarget = useCallback(async () => {
    if (!selectedPeriodId) return;
    setLoadingActuals(true);
    try {
      const data = await analyticsApi.actualVsTarget.get({
        financial_period_id: selectedPeriodId,
      });
      setActualVsTargetRows(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load actual vs target:', err);
      setActualVsTargetRows([]);
    } finally {
      setLoadingActuals(false);
    }
  }, [selectedPeriodId]);

  useEffect(() => {
    if (selectedPeriodId && activeTab === 'targets_vs_actuals') {
      fetchActualVsTarget();
    }
  }, [selectedPeriodId, activeTab, fetchActualVsTarget]);

  // 5. Fetch Targets List
  const fetchTargets = useCallback(async () => {
    setLoadingTargets(true);
    try {
      const res = await analyticsApi.targets.list({ page_size: 100 });
      setTargets(res.results || []);
    } catch (err) {
      console.error('Failed to load targets:', err);
      setTargets([]);
    } finally {
      setLoadingTargets(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === 'manage_targets') {
      fetchTargets();
    }
  }, [activeTab, fetchTargets]);

  const [refreshing, setRefreshing] = useState(false);

  const handleRefreshAnalytics = async () => {
    if (!selectedPeriodId) return;
    setRefreshing(true);
    try {
      await analyticsApi.refresh({ financial_period_id: selectedPeriodId });
      toast({ type: 'success', title: 'Analytics Refreshed', description: 'Snapshot analytics updated for period.' });
      if (activeTab === 'rankings') void fetchEntityRankings();
      if (activeTab === 'comparison') void fetchPeriodComparison();
      if (activeTab === 'targets_vs_actuals') void fetchActualVsTarget();
      if (activeTab === 'manage_targets') void fetchTargets();
    } catch {
      toast({ type: 'error', title: 'Refresh Failed', description: 'Could not refresh analytics snapshots.' });
    } finally {
      setRefreshing(false);
    }
  };

  // Target modal open for create
  function openCreateTargetModal() {

    setEditingTarget(null);
    setTargetForm({
      kpi_definition: kpiDefs[0]?.id || '',
      scope_type: 'company',
      scope_id: companyId,
      financial_period: selectedPeriodId || periods[0]?.id || '',
      target_value: '100000',
    });
    setTargetModalOpen(true);
  }

  // Target modal open for edit
  function openEditTargetModal(target: Target) {
    setEditingTarget(target);
    setTargetForm({
      kpi_definition: target.kpi_definition,
      scope_type: target.scope_type,
      scope_id: target.scope_id,
      financial_period: target.financial_period,
      target_value: String(target.target_value),
    });
    setTargetModalOpen(true);
  }

  // Save Target (Create or Update)
  async function handleSaveTarget(e: React.FormEvent) {
    e.preventDefault();
    if (!targetForm.kpi_definition || !targetForm.financial_period || !targetForm.target_value) {
      toast({ type: 'warning', title: 'Missing fields', description: 'Please complete required fields.' });
      return;
    }

    try {
      if (editingTarget) {
        await analyticsApi.targets.update(editingTarget.id, {
          target_value: Number(targetForm.target_value),
        });
        toast({ type: 'success', title: 'Target Updated', description: 'Target value updated successfully.' });
      } else {
        await analyticsApi.targets.create({
          company: companyId,
          kpi_definition: targetForm.kpi_definition,
          scope_type: targetForm.scope_type,
          scope_id: targetForm.scope_type === 'company' ? companyId : targetForm.scope_id || companyId,
          financial_period: targetForm.financial_period,
          target_value: Number(targetForm.target_value),
        });
        toast({ type: 'success', title: 'Target Created', description: 'New performance target established.' });
      }
      setTargetModalOpen(false);
      fetchTargets();
      if (activeTab === 'targets_vs_actuals') {
        fetchActualVsTarget();
      }
    } catch (err: unknown) {
      toast({
        type: 'error',
        title: 'Error Saving Target',
        description: err instanceof Error ? err.message : 'Operation failed.',
      });
    }
  }

  // Delete Target
  async function handleDeleteTarget(id: string) {
    if (!window.confirm('Are you sure you want to delete this target?')) return;
    try {
      await analyticsApi.targets.delete(id);
      toast({ type: 'success', title: 'Target Removed', description: 'Performance target deleted.' });
      fetchTargets();
    } catch (err: unknown) {
      toast({
        type: 'error',
        title: 'Delete Failed',
        description: err instanceof Error ? err.message : 'Could not delete target.',
      });
    }
  }

  // KPI ranking columns
  const rankingColumns: Column<CompareEntitiesRow>[] = [
    {
      key: 'rank',
      header: 'Rank',
      render: (r) => (
        <span
          className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${
            r.rank === 1
              ? 'bg-amber-100 text-amber-800'
              : r.rank === 2
              ? 'bg-slate-200 text-slate-700'
              : r.rank === 3
              ? 'bg-amber-50 text-amber-900 border border-amber-200'
              : 'text-slate-500'
          }`}
        >
          {r.rank}
        </span>
      ),
    },
    {
      key: 'name',
      header: 'Entity',
      render: (r) => (
        <div>
          <p className="font-semibold text-brand-950">{r.entity_name || 'N/A'}</p>
          <p className="text-[11px] text-slate-500">{r.entity_code}</p>
        </div>
      ),
    },
    {
      key: 'value',
      header: 'Value',
      align: 'right',
      render: (r) => {
        const val = Number(r.metric_value ?? 0);
        const isCurrency = ['revenue', 'profit', 'profit_per_trip'].includes(rankingKpi);
        return (
          <span className="font-mono font-semibold text-brand-900">
            {isCurrency ? formatCurrency(val) : formatNumber(val)}
          </span>
        );
      },
    },
  ];

  // Actual vs Target Columns
  const actualVsTargetColumns: Column<ActualVsTargetRow>[] = [
    {
      key: 'scope',
      header: 'Scope',
      render: (r) => (
        <div>
          <span className="font-semibold text-brand-950 capitalize">{r.scope_name}</span>
          <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600 uppercase">
            {r.scope_type}
          </span>
        </div>
      ),
    },
    {
      key: 'kpi',
      header: 'KPI Code',
      render: (r) => <span className="font-mono text-xs text-brand-800">{r.kpi_code}</span>,
    },
    {
      key: 'target',
      header: 'Target',
      align: 'right',
      render: (r) => (
        <span className="text-slate-600 font-medium">
          {formatNumber(Number(r.target_value))}
        </span>
      ),
    },
    {
      key: 'actual',
      header: 'Actual',
      align: 'right',
      render: (r) => (
        <span className="font-semibold text-brand-900">
          {formatNumber(Number(r.actual_value))}
        </span>
      ),
    },
    {
      key: 'variance',
      header: 'Variance',
      align: 'right',
      render: (r) => {
        const v = Number(r.variance);
        return (
          <span className={`font-semibold ${v >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
            {v >= 0 ? '+' : ''}
            {formatNumber(v)}
          </span>
        );
      },
    },
    {
      key: 'pct',
      header: 'Achievement %',
      align: 'right',
      render: (r) => {
        const pct = r.variance_pct != null ? Number(r.variance_pct) : 0;
        const tone = pct >= 0 ? 'success' : pct >= -10 ? 'warning' : 'danger';
        return (
          <Badge tone={tone}>
            {pct >= 0 ? '+' : ''}
            {pct.toFixed(1)}%
          </Badge>
        );
      },
    },
  ];

  // Target Management Columns
  const targetColumns: Column<Target>[] = [
    {
      key: 'kpi',
      header: 'KPI Definition',
      render: (t) => (
        <div>
          <p className="font-semibold text-brand-900">{t.kpi_name || t.kpi_code || 'KPI'}</p>
          <span className="text-[11px] font-mono text-slate-500">{t.kpi_code}</span>
        </div>
      ),
    },
    {
      key: 'scope',
      header: 'Scope',
      render: (t) => (
        <Badge tone="info" className="capitalize">
          {t.scope_type}
        </Badge>
      ),
    },
    {
      key: 'period',
      header: 'Period',
      render: (t) => {
        const p = periods.find((item) => item.id === t.financial_period);
        return <span className="text-xs text-slate-700">{p?.name || t.financial_period}</span>;
      },
    },
    {
      key: 'target_value',
      header: 'Target Value',
      align: 'right',
      render: (t) => (
        <span className="font-mono font-bold text-brand-950">
          {formatNumber(Number(t.target_value))}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (t) => (
        <div className="flex items-center justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => openEditTargetModal(t)}
            title="Edit Target"
          >
            Edit
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => handleDeleteTarget(t.id)}
            title="Delete Target"
            className="text-rose-600 hover:text-rose-700"
          >
            <Trash2 size={13} />
          </Button>
        </div>
      ),
    },
  ];

  // Ranking chart data
  const rankingChartData = useMemo(() => {
    return entityRows.slice(0, 10).map((r) => ({
      name: r.entity_code || r.entity_name || 'Item',
      value: Number(r.metric_value ?? 0),
    }));
  }, [entityRows]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics & Intelligence"
        description="Cross-cutting operational benchmarks, driver and customer rankings, multi-period comparisons, and KPI performance targets."
        breadcrumbs={[{ label: 'Analytics' }, { label: 'Intelligence' }]}
        actions={
          <div className="flex items-center gap-3">
            {periods.length > 0 && (
              <Select
                value={selectedPeriodId}
                onChange={(e) => setSelectedPeriodId(e.target.value)}
                options={periods.map((p) => ({
                  label: `${p.name} (${p.status})`,
                  value: p.id,
                }))}
                className="w-52"
              />
            )}
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              loading={refreshing}
              onClick={handleRefreshAnalytics}
              disabled={!selectedPeriodId}
            >
              Refresh Analytics
            </Button>
            {activeTab === 'manage_targets' && (
              <Button variant="primary" icon={Plus} onClick={openCreateTargetModal}>
                New Target
              </Button>
            )}

          </div>
        }
      />

      <Tabs
        value={activeTab}
        onChange={setActiveTab}
        tabs={[
          { id: 'rankings', label: 'Entity Rankings & Benchmarks' },
          { id: 'comparison', label: 'Period-over-Period Delta' },
          { id: 'targets_vs_actuals', label: 'Actuals vs Targets' },
          { id: 'manage_targets', label: 'KPI Target Setting' },
        ]}
      />

      {/* TAB 1: RANKINGS */}
      {activeTab === 'rankings' && (
        <div className="space-y-6">
          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Entity Category:
                </span>
                <div className="flex items-center rounded-lg bg-slate-100 p-1">
                  {(
                    [
                      { id: 'driver', label: 'Drivers', icon: Users },
                      { id: 'customer', label: 'Customers', icon: Briefcase },
                      { id: 'vehicle', label: 'Vehicles', icon: Truck },
                      { id: 'route', label: 'Routes', icon: MapPin },
                    ] as const
                  ).map((btn) => {
                    const Icon = btn.icon;
                    return (
                      <button
                        key={btn.id}
                        onClick={() => {
                          setEntityType(btn.id);
                          if (btn.id === 'driver') setRankingKpi('trips');
                          else if (btn.id === 'customer') setRankingKpi('profit');
                          else if (btn.id === 'vehicle') setRankingKpi('profit');
                          else setRankingKpi('revenue');
                        }}
                        className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                          entityType === btn.id
                            ? 'bg-white text-brand-900 shadow-xs'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        <Icon size={14} />
                        {btn.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Benchmark Metric:
                </span>
                <Select
                  value={rankingKpi}
                  onChange={(e) => setRankingKpi(e.target.value)}
                  options={[
                    { label: 'Total Revenue', value: 'revenue' },
                    { label: 'Gross Profit', value: 'profit' },
                    { label: 'Trips Completed', value: 'trips' },
                    { label: 'Distance (Km)', value: 'km' },
                    { label: 'Profit Per Trip', value: 'profit_per_trip' },
                    { label: 'Revenue Per Km', value: 'revenue_per_km' },
                    { label: 'Cost Per Km', value: 'cost_per_km' },
                  ]}
                  className="w-48"
                />
              </div>
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <ChartCard
              title={`Top 10 ${entityType.toUpperCase()} Rankings`}
              subtitle={`Ranked by ${rankingKpi.replace(/_/g, ' ')} for selected period`}
              className="lg:col-span-2"
            >
              {rankingChartData.length === 0 ? (
                <div className="py-16 text-center text-xs text-slate-400">
                  No data available for this metric and period.
                </div>
              ) : (
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={rankingChartData} margin={{ left: -10, right: 10, top: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#eef1f6" vertical={false} />
                    <XAxis
                      dataKey="name"
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      axisLine={false}
                      tickLine={false}
                      width={65}
                    />
                    <Tooltip
                      cursor={{ fill: '#f8fafc' }}
                      content={<ChartTooltip formatter={(v) => [formatNumber(Number(v)), rankingKpi]} />}
                    />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]} fill="#1d5b72" barSize={32}>
                      {rankingChartData.map((_, i) => (
                        <Cell key={i} fill={BAR_COLORS[i % BAR_COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </ChartCard>

            <Card className="flex flex-col">
              <div className="border-b border-slate-100 p-4">
                <h3 className="font-display text-sm font-semibold text-brand-950">
                  Leaderboard
                </h3>
                <p className="text-xs text-slate-500">
                  Top performing {entityType}s by {rankingKpi}
                </p>
              </div>
              <div className="flex-1 overflow-auto">
                <DataTable
                  columns={rankingColumns}
                  data={entityRows}
                  keyField={(r) => r.entity_id}
                  loading={loadingEntities}
                  pageSize={8}
                  emptyTitle="No entity records"
                />
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* TAB 2: PERIOD COMPARISON */}
      {activeTab === 'comparison' && (
        <div className="space-y-6">
          <Card className="p-5">
            <h3 className="font-display text-sm font-semibold text-brand-950">
              Period Comparative Parameters
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Select two financial periods to compute variance, growth trajectory, and delta percentage.
            </p>

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className="text-xs font-medium text-slate-600">Base Period (Period A)</label>
                <Select
                  value={periodA}
                  onChange={(e) => setPeriodA(e.target.value)}
                  options={periods.map((p) => ({ label: p.name, value: p.id }))}
                  className="mt-1"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-slate-600">Comparative Period (Period B)</label>
                <Select
                  value={periodB}
                  onChange={(e) => setPeriodB(e.target.value)}
                  options={periods.map((p) => ({ label: p.name, value: p.id }))}
                  className="mt-1"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-slate-600">Comparison Metric</label>
                <Select
                  value={comparisonKpi}
                  onChange={(e) => setComparisonKpi(e.target.value)}
                  options={[
                    { label: 'Revenue', value: 'revenue' },
                    { label: 'Gross Margin / Profit', value: 'profit' },
                    { label: 'Gross Margin %', value: 'gross_margin_pct' },
                    { label: 'Total Trips', value: 'trips' },
                    { label: 'Total Km Driven', value: 'km' },
                    { label: 'Fuel Km / Litre', value: 'fuel_km_per_litre' },
                    { label: 'On-Time Delivery %', value: 'on_time_delivery_pct' },
                    { label: 'Revenue / Km', value: 'revenue_per_km' },
                    { label: 'Cost / Km', value: 'cost_per_km' },
                  ]}
                  className="mt-1"
                />
              </div>
            </div>
          </Card>

          {comparisonResult && (
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
              <KpiCard
                index={0}
                label={`Period A: ${periods.find((p) => p.id === periodA)?.name || 'Period A'}`}
                value={Number(comparisonResult.value_a ?? 0)}
                format={(v) => formatNumber(v)}
                icon={TrendingUp}
                accent="brand"
              />

              <KpiCard
                index={1}
                label={`Period B: ${periods.find((p) => p.id === periodB)?.name || 'Period B'}`}
                value={Number(comparisonResult.value_b ?? 0)}
                format={(v) => formatNumber(v)}
                icon={BarChart3}
                accent="teal"
              />

              <Card className="flex flex-col justify-center p-5">
                <span className="text-xs font-medium text-slate-500">Period Delta & Trajectory</span>
                <div className="mt-2 flex items-baseline gap-2">
                  <span
                    className={`font-display text-2xl font-bold ${
                      Number(comparisonResult.change ?? 0) >= 0 ? 'text-emerald-600' : 'text-rose-600'
                    }`}
                  >
                    {Number(comparisonResult.change ?? 0) >= 0 ? '+' : ''}
                    {formatNumber(Number(comparisonResult.change ?? 0))}
                  </span>
                  <Badge
                    tone={Number(comparisonResult.change_pct ?? 0) >= 0 ? 'success' : 'danger'}
                  >
                    {Number(comparisonResult.change_pct ?? 0) >= 0 ? '+' : ''}
                    {Number(comparisonResult.change_pct ?? 0).toFixed(1)}%
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {Number(comparisonResult.change ?? 0) >= 0
                    ? 'Growth observed across the comparative period.'
                    : 'Decline recorded between chosen financial periods.'}
                </p>
              </Card>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: ACTUAL VS TARGETS */}
      {activeTab === 'targets_vs_actuals' && (
        <div className="space-y-6">
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 p-5">
              <div>
                <h3 className="font-display text-[15px] font-semibold text-brand-950">
                  Realized Performance vs Targets
                </h3>
                <p className="text-xs text-slate-500">
                  Track actual results vs goal targets set for this financial period
                </p>
              </div>
              <TargetIcon size={18} className="text-slate-400" />
            </div>

            <DataTable
              columns={actualVsTargetColumns}
              data={actualVsTargetRows}
              keyField={(r) => `${r.scope_id}-${r.kpi_code}`}
              loading={loadingActuals}
              pageSize={10}
              emptyTitle="No targets defined for this period"
              emptyDescription="Switch to the 'KPI Target Setting' tab to configure goals."
            />
          </Card>
        </div>
      )}

      {/* TAB 4: MANAGE TARGETS */}
      {activeTab === 'manage_targets' && (
        <div className="space-y-6">
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 p-5">
              <div>
                <h3 className="font-display text-[15px] font-semibold text-brand-950">
                  Performance Targets Configuration
                </h3>
                <p className="text-xs text-slate-500">
                  Set baseline goals by company, branch, vehicle, or driver
                </p>
              </div>
              <Button variant="primary" size="sm" icon={Plus} onClick={openCreateTargetModal}>
                Add Target
              </Button>
            </div>

            <DataTable
              columns={targetColumns}
              data={targets}
              keyField={(t) => t.id}
              loading={loadingTargets}
              pageSize={10}
              emptyTitle="No targets configured yet"
              emptyDescription="Establish performance targets to measure against actual operational output."
            />
          </Card>
        </div>
      )}

      {/* Target Modal */}
      <Modal
        open={targetModalOpen}
        onClose={() => setTargetModalOpen(false)}
        title={editingTarget ? 'Edit Target' : 'Create Performance Target'}
      >
        <form onSubmit={handleSaveTarget} className="space-y-4">
          <Field label="KPI Definition" required>
            <Select
              value={targetForm.kpi_definition}
              onChange={(e) => setTargetForm((f) => ({ ...f, kpi_definition: e.target.value }))}
              options={kpiDefs.map((k) => ({
                label: `${k.name} (${k.code}) [${k.unit}]`,
                value: k.id,
              }))}
              disabled={!!editingTarget}
            />
          </Field>

          <Field label="Financial Period" required>
            <Select
              value={targetForm.financial_period}
              onChange={(e) => setTargetForm((f) => ({ ...f, financial_period: e.target.value }))}
              options={periods.map((p) => ({ label: p.name, value: p.id }))}
              disabled={!!editingTarget}
            />
          </Field>

          {!editingTarget && (
            <>
              <Field label="Scope Type" required>
                <Select
                  value={targetForm.scope_type}
                  onChange={(e) =>
                    setTargetForm((f) => ({
                      ...f,
                      scope_type: e.target.value as any,
                      scope_id: e.target.value === 'company' ? companyId : '',
                    }))
                  }
                  options={[
                    { label: 'Company-wide', value: 'company' },
                    { label: 'Branch', value: 'branch' },
                    { label: 'Vehicle', value: 'vehicle' },
                    { label: 'Driver', value: 'driver' },
                    { label: 'Customer', value: 'customer' },
                  ]}
                />
              </Field>

              {targetForm.scope_type !== 'company' && (
                <Field label="Scope Target ID (UUID)" required>
                  <Input
                    value={targetForm.scope_id}
                    onChange={(e) => setTargetForm((f) => ({ ...f, scope_id: e.target.value }))}
                    placeholder="Enter branch, vehicle, or driver UUID"
                  />
                </Field>
              )}
            </>
          )}

          <Field label="Target Goal Value" required>
            <Input
              type="number"
              step="any"
              value={targetForm.target_value}
              onChange={(e) => setTargetForm((f) => ({ ...f, target_value: e.target.value }))}
              placeholder="e.g. 150000"
            />
          </Field>

          <div className="flex justify-end gap-3 pt-3">
            <Button variant="secondary" onClick={() => setTargetModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit">
              {editingTarget ? 'Save Changes' : 'Create Target'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
