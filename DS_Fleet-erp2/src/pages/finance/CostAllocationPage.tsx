import { useCallback, useEffect, useMemo, useState } from 'react';
import { Calculator, RefreshCw, Sparkles } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Field, Input, Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDateTime } from '@/lib/format';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage } from '@/lib/errorUtils';
import {
  costsApi,
  extractResults,
  type CostAllocation,
  type CostAllocationRequest,
  type FinancialPeriod,
  type CostCentre,
  type Expense,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults as extractMdResults,
  type Vehicle,
} from '@/lib/masterdataApi';

const BASIS_OPTIONS = [
  { label: 'KM Driven (Distance-Weighted)', value: 'km' },
  { label: 'Trip Count (Trips-Weighted)', value: 'trips' },
  { label: 'Fixed Equal (Equal Share per Vehicle)', value: 'fixed' },
];

export function CostAllocationPage() {
  const { user, currentCompany, can } = useAuth();
  const companyId = currentCompany?.id || user?.companies?.[0]?.id || '';
  const toast = useToast();
  const { currencyCode } = getAppSettings();

  const [allocations, setAllocations] = useState<CostAllocation[]>([]);
  const [financialPeriods, setFinancialPeriods] = useState<FinancialPeriod[]>([]);
  const [costCentres, setCostCentres] = useState<CostCentre[]>([]);
  const [approvedExpenses, setApprovedExpenses] = useState<Expense[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Allocation Form State
  const [periodId, setPeriodId] = useState('');
  const [sourceType, setSourceType] = useState<'overhead' | 'expense'>('overhead');
  const [selectedExpenseId, setSelectedExpenseId] = useState('');
  const [costCentreId, setCostCentreId] = useState('');
  const [amount, setAmount] = useState('');
  const [basis, setBasis] = useState<'km' | 'trips' | 'fixed'>('fixed');

  // Filter state for table
  const [filterPeriod, setFilterPeriod] = useState('');
  const [filterVehicle, setFilterVehicle] = useState('');

  // Load auxiliary and allocation data
  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [allocRes, periodRes, ccRes, expRes, vehRes] = await Promise.all([
        costsApi.costAllocations.list({ page_size: 200 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.financialPeriods.list({ page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.costCentres.list({ page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.expenses.list({ status: 'approved', page_size: 200 }, signal).catch(() => ({ count: 0, results: [] })),
        masterdataApi.vehicles.list({ page_size: 200 }).catch(() => ({ count: 0, results: [] })),
      ]);

      const allPeriods = extractResults(periodRes);
      setAllocations(extractResults(allocRes));
      setFinancialPeriods(allPeriods);
      setCostCentres(extractResults(ccRes));
      setApprovedExpenses(extractResults(expRes));
      setVehicles(extractMdResults(vehRes));

      // Auto-select first open period if available
      const firstOpen = allPeriods.find((p) => p.status === 'open');
      if (firstOpen && !periodId) {
        setPeriodId(firstOpen.id);
      }

      setError(null);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError') {
        setError(getErrorMessage(err, 'Failed to load cost allocation data.'));
      }
    } finally {
      setLoading(false);
    }
  }, [periodId]);

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData]);

  // Maps
  const vehicleMap = useMemo(() => new Map(vehicles.map((v) => [v.id, v])), [vehicles]);
  const periodMap = useMemo(() => new Map(financialPeriods.map((p) => [p.id, p])), [financialPeriods]);
  const costCentreMap = useMemo(() => new Map(costCentres.map((c) => [c.id, c])), [costCentres]);

  // When source expense changes, prefill amount
  const handleExpenseSelect = (expId: string) => {
    setSelectedExpenseId(expId);
    const exp = approvedExpenses.find((e) => e.id === expId);
    if (exp) {
      setAmount(String(exp.amount || ''));
      if (exp.cost_centre) setCostCentreId(exp.cost_centre);
    }
  };

  const handleExecuteAllocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!can('costs:allocate')) {
      toast({
        type: 'error',
        title: 'Permission Denied',
        description: 'You do not have permission costs:allocate to allocate fleet expenses.',
      });
      return;
    }

    if (!periodId) {
      toast({ type: 'warning', title: 'Missing Period', description: 'Please select an open financial period.' });
      return;
    }

    if (sourceType === 'expense' && !selectedExpenseId) {
      toast({ type: 'warning', title: 'Missing Expense', description: 'Please select an approved source expense.' });
      return;
    }

    const parsedAmount = parseFloat(amount);
    if (isNaN(parsedAmount) || parsedAmount <= 0) {
      toast({ type: 'warning', title: 'Invalid Amount', description: 'Please specify a positive allocation amount.' });
      return;
    }

    setSubmitting(true);
    try {
      const payload: CostAllocationRequest = {
        company_id: companyId,
        financial_period_id: periodId,
        source_type: sourceType,
        basis,
        amount: parsedAmount.toFixed(2),
        source_id: sourceType === 'expense' ? selectedExpenseId : null,
        cost_centre_id: costCentreId ? costCentreId : null,
      };

      const result = await costsApi.costAllocations.allocate(payload);
      toast({
        type: 'success',
        title: 'Cost Allocation Completed',
        description: result.message || `Allocated across ${result.count} vehicles.`,
      });

      // Clear or reset fields
      if (sourceType === 'overhead') {
        setAmount('');
      } else {
        setSelectedExpenseId('');
        setAmount('');
      }

      await loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Allocation Failed',
        description: getErrorMessage(err, 'Failed to execute cost allocation.'),
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Filtered allocations table data
  const filteredAllocations = useMemo(() => {
    return allocations.filter((item) => {
      if (filterPeriod && item.financial_period !== filterPeriod) return false;
      if (filterVehicle && item.vehicle !== filterVehicle) return false;
      return true;
    });
  }, [allocations, filterPeriod, filterVehicle]);

  const totalAllocatedAmount = useMemo(() => {
    return filteredAllocations.reduce((sum, item) => sum + (parseFloat(String(item.amount)) || 0), 0);
  }, [filteredAllocations]);

  const distinctVehicles = useMemo(() => {
    return new Set(filteredAllocations.map((a) => a.vehicle)).size;
  }, [filteredAllocations]);

  const columns: Column<CostAllocation>[] = [
    {
      key: 'financial_period',
      header: 'Financial Period',
      render: (r) => {
        const p = periodMap.get(r.financial_period);
        return <span className="font-semibold text-slate-800 text-xs font-mono">{p?.name || p?.period_no || 'Period'}</span>;
      },
    },
    {
      key: 'source_type',
      header: 'Source',
      render: (r) => (
        <Badge tone={r.source_type === 'overhead' ? 'warning' : 'info'} className="capitalize text-[11px]">
          {r.source_type}
        </Badge>
      ),
    },
    {
      key: 'cost_centre',
      header: 'Cost Centre',
      render: (r) => {
        if (!r.cost_centre) return <span className="text-slate-400 text-xs">—</span>;
        const cc = costCentreMap.get(r.cost_centre);
        return <span className="text-slate-600 text-xs">{cc?.name || cc?.code || 'Cost Centre'}</span>;
      },
    },
    {
      key: 'vehicle',
      header: 'Assigned Vehicle',
      render: (r) => {
        const v = vehicleMap.get(r.vehicle);
        return (
          <span className="font-medium text-slate-800 text-xs">
            {v ? `${v.unit_no} (${v.registration_no || 'No Reg'})` : `Unit ${r.vehicle.slice(0, 8)}`}
          </span>
        );
      },
    },
    {
      key: 'basis',
      header: 'Distribution Basis',
      render: (r) => (
        <span className="text-slate-600 text-xs uppercase font-mono tracking-wider">
          {r.basis}
        </span>
      ),
    },
    {
      key: 'amount',
      header: 'Allocated Share',
      align: 'right',
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {formatCurrency(r.amount)}
        </span>
      ),
    },
    {
      key: 'created_at',
      header: 'Allocated Date',
      render: (r) => (
        <span className="text-slate-500 text-xs">
          {formatDateTime(r.created_at)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      <PageHeader
        title="Fleet Cost Allocation"
        breadcrumbs={[{ label: 'Finance' }, { label: 'Cost Allocation' }]}
        description="Distribute corporate overheads or common fleet operational expenses across active vehicles."
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            onClick={() => loadData()}
            disabled={loading}
          >
            Refresh
          </Button>
        }
      />

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
          {error}
        </div>
      )}

      {/* Allocation Execution Form Card */}
      <Card>
        <CardHeader
          title="Distribute Costs Across Vehicles"
          subtitle="Select an open financial period and configure your overhead or expense allocation run."
          action={
            <div className="flex items-center gap-1.5 text-xs text-slate-500 font-medium">
              <Calculator size={14} className="text-brand-600" />
              Automated share calculation
            </div>
          }
        />
        <CardBody>
          <form onSubmit={handleExecuteAllocation} className="space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <Field label="Financial Accounting Period" required hint="Must be an open period.">
                <Select
                  value={periodId}
                  onChange={(e) => setPeriodId(e.target.value)}
                  options={financialPeriods.map((p) => ({
                    label: `${p.name || p.period_no} (${p.status})`,
                    value: p.id,
                  }))}
                  placeholder="Select financial period..."
                />
              </Field>

              <Field label="Source Cost Type" required hint="Overhead disbursement or expense reclassification.">
                <Select
                  value={sourceType}
                  onChange={(e) => {
                    const st = e.target.value as 'overhead' | 'expense';
                    setSourceType(st);
                    if (st === 'overhead') {
                      setSelectedExpenseId('');
                    }
                  }}
                  options={[
                    { label: 'General Overhead (Direct Amount)', value: 'overhead' },
                    { label: 'Specific Approved Expense (Reallocate)', value: 'expense' },
                  ]}
                />
              </Field>

              {sourceType === 'expense' ? (
                <Field label="Source Approved Expense" required hint="Select an approved operational expense.">
                  <Select
                    value={selectedExpenseId}
                    onChange={(e) => handleExpenseSelect(e.target.value)}
                    options={approvedExpenses.map((exp) => ({
                      label: `${exp.expense_no} • ${formatCurrency(exp.amount)} (${exp.status})`,
                      value: exp.id,
                    }))}
                    placeholder={
                      approvedExpenses.length > 0 ? 'Select approved expense...' : 'No approved expenses found'
                    }
                  />
                </Field>
              ) : (
                <Field label={`Total Overhead Amount (${currencyCode})`} required hint="Total sum to distribute across fleet.">
                  <Input
                    type="number"
                    step="0.01"
                    min="0.01"
                    placeholder="e.g. 5000.00"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                </Field>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2 border-t border-slate-100">
              {sourceType === 'expense' && (
                <Field label={`Amount to Allocate (${currencyCode})`} required hint="Can allocate full or partial expense amount.">
                  <Input
                    type="number"
                    step="0.01"
                    min="0.01"
                    placeholder="0.00"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                </Field>
              )}

              <Field label="Cost Centre (Optional)" hint="Department / operational branch code.">
                <Select
                  value={costCentreId}
                  onChange={(e) => setCostCentreId(e.target.value)}
                  options={costCentres.map((c) => ({
                    label: `${c.code} — ${c.name}`,
                    value: c.id,
                  }))}
                  placeholder="Optional: select cost centre..."
                />
              </Field>

              <Field label="Distribution Basis" required hint="Weighting formula for vehicle allocations.">
                <Select
                  value={basis}
                  onChange={(e) => setBasis(e.target.value as 'km' | 'trips' | 'fixed')}
                  options={BASIS_OPTIONS}
                />
              </Field>
            </div>

            <div className="flex items-center justify-between pt-3 border-t border-slate-100">
              <span className="text-xs text-slate-500">
                {amount && !isNaN(parseFloat(amount)) ? (
                  <>Distributing <strong className="text-slate-800 font-mono">{formatCurrency(parseFloat(amount))}</strong> across active company vehicles.</>
                ) : (
                  'Enter allocation parameters to calculate per-vehicle shares.'
                )}
              </span>
              <Button
                type="submit"
                variant="primary"
                icon={Sparkles}
                disabled={submitting || !periodId || !amount}
              >
                {submitting ? 'Allocating...' : 'Execute Allocation'}
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>

      {/* KPI Overview Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Total Cost Distributed</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {formatCurrency(totalAllocatedAmount)}
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Vehicles Assigned</span>
          <span className="text-lg font-bold text-brand-900 font-mono mt-0.5 block">
            {distinctVehicles} vehicles
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Allocation Shares Logged</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {filteredAllocations.length} records
          </span>
        </div>
      </div>

      {/* Allocation History Table */}
      <Card>
        <CardHeader
          title={`Cost Allocation History (${filteredAllocations.length})`}
          subtitle="Historical per-vehicle shares calculated and booked for financial periods."
          action={
            <Toolbar className="p-0 border-0 flex gap-2">
              <Select
                value={filterPeriod}
                onChange={(e) => setFilterPeriod(e.target.value)}
                className="w-44"
                options={[
                  { label: 'All Periods', value: '' },
                  ...financialPeriods.map((p) => ({ label: p.name || p.period_no, value: p.id })),
                ]}
              />
              <Select
                value={filterVehicle}
                onChange={(e) => setFilterVehicle(e.target.value)}
                className="w-44"
                options={[
                  { label: 'All Vehicles', value: '' },
                  ...vehicles.map((v) => ({ label: v.unit_no, value: v.id })),
                ]}
              />
            </Toolbar>
          }
        />
        <CardBody className="p-0">
          <DataTable<CostAllocation>
            columns={columns}
            data={filteredAllocations}
            keyField={(item) => item.id}
            loading={loading}
            emptyTitle="No cost allocations recorded"
            emptyDescription="No allocations match the selected financial period and vehicle filters."
          />
        </CardBody>
      </Card>
    </div>
  );
}

export default CostAllocationPage;
