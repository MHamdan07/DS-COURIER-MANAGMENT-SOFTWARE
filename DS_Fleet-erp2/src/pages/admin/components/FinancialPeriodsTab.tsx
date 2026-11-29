import { useEffect, useState, useMemo } from 'react';
import { Plus, Lock, Unlock, Edit2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDate } from '@/lib/utils';
import { formatPeriodLabel } from '@/lib/format';
import { adminApi, extractResults, type FinancialPeriod } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

export function FinancialPeriodsTab() {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const [periods, setPeriods] = useState<FinancialPeriod[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingPeriod, setEditingPeriod] = useState<FinancialPeriod | null>(null);
  const [fiscalYear, setFiscalYear] = useState(new Date().getFullYear());
  const [periodNo, setPeriodNo] = useState(1);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);

  const canWrite = can('platform:write') || can('finance:close_period');

  const loadData = () => {
    setLoading(true);
    adminApi.financialPeriods
      .list()
      .then((res) => {
        const sorted = extractResults(res).sort((a, b) => {
          if (b.fiscal_year !== a.fiscal_year) return b.fiscal_year - a.fiscal_year;
          return b.period_no - a.period_no;
        });
        setPeriods(sorted);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingPeriod(null);
    const currentYear = new Date().getFullYear();
    const currentMonth = new Date().getMonth() + 1;
    setFiscalYear(currentYear);
    setPeriodNo(currentMonth);
    const moStr = String(currentMonth).padStart(2, '0');
    setStartDate(`${currentYear}-${moStr}-01`);
    const lastDay = new Date(currentYear, currentMonth, 0).getDate();
    setEndDate(`${currentYear}-${moStr}-${String(lastDay).padStart(2, '0')}`);
    setModalOpen(true);
  };

  const openEdit = (p: FinancialPeriod) => {
    setEditingPeriod(p);
    setFiscalYear(p.fiscal_year);
    setPeriodNo(p.period_no);
    setStartDate(p.start_date);
    setEndDate(p.end_date);
    setModalOpen(true);
  };

  const handleStartDateChange = (val: string) => {
    setStartDate(val);
    if (val) {
      const parts = val.split('-');
      if (parts.length === 3) {
        const yr = parseInt(parts[0], 10);
        const mo = parseInt(parts[1], 10);
        if (!isNaN(yr)) setFiscalYear(yr);
        if (!isNaN(mo)) setPeriodNo(mo);
        const lastDay = new Date(yr, mo, 0).getDate();
        setEndDate(`${parts[0]}-${parts[1]}-${String(lastDay).padStart(2, '0')}`);
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);

    const derivedPeriodNo = startDate ? parseInt(startDate.split('-')[1], 10) : Number(periodNo);
    const payload = {
      fiscal_year: Number(fiscalYear),
      period_no: derivedPeriodNo,
      start_date: startDate,
      end_date: endDate,
      status: 'open' as const,
      company: currentCompany?.id,
    };

    try {
      if (editingPeriod) {
        await adminApi.financialPeriods.update(editingPeriod.id, payload);
        toast({
          type: 'success',
          title: 'Financial Period Updated',
          description: `FY${payload.fiscal_year} Period ${payload.period_no} has been updated.`,
        });
      } else {
        await adminApi.financialPeriods.create(payload);
        toast({
          type: 'success',
          title: 'Financial Period Opened',
          description: `FY${payload.fiscal_year} Period ${payload.period_no} is now available.`,
        });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: editingPeriod ? 'Failed to update period' : 'Failed to create period',
        description: err instanceof ApiError ? err.message : 'Action failed.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleStatus = async (p: FinancialPeriod) => {
    setTogglingId(p.id);
    const newStatus = p.status === 'open' ? 'closed' : 'open';
    try {
      await adminApi.financialPeriods.update(p.id, { status: newStatus });
      toast({
        type: 'success',
        title: `Period ${newStatus === 'open' ? 'Reopened' : 'Closed'}`,
        description: `FY${p.fiscal_year} Period ${p.period_no} is now ${newStatus}.`,
      });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not change period status',
        description: err instanceof ApiError ? err.message : 'Action failed.',
      });
    } finally {
      setTogglingId(null);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return periods;
    const q = search.toLowerCase();
    return periods.filter(
      (p) =>
        String(p.fiscal_year).includes(q) ||
        String(p.period_no).includes(q) ||
        p.status.toLowerCase().includes(q)
    );
  }, [periods, search]);

  const columns: Column<FinancialPeriod>[] = [
    {
      key: 'period',
      header: 'Financial Period',
      render: (p) => (
        <div>
          <span className="font-semibold text-brand-950">
            {formatPeriodLabel(p)}
          </span>
        </div>
      ),
    },
    {
      key: 'dates',
      header: 'Date Range',
      render: (p) => (
        <span className="text-xs text-slate-600">
          {formatDate(p.start_date)} — {formatDate(p.end_date)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Lock Status',
      render: (p) =>
        p.status === 'open' ? (
          <Badge tone="success">
            Open for Postings
          </Badge>
        ) : (
          <Badge tone="neutral">
            Locked / Closed
          </Badge>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (p) =>
        canWrite && (
          <div className="flex items-center justify-end gap-1">
            {p.status === 'open' ? (
              (p.entries_count === 0 || !p.entries_count) ? (
                <Button
                  variant="ghost"
                  size="xs"
                  className="text-brand-700 hover:bg-brand-50"
                  icon={Edit2}
                  onClick={() => openEdit(p)}
                >
                  Edit
                </Button>
              ) : (
                <span title={`Cannot edit: period already contains ${p.entries_count} journal posting(s).`}>
                  <Button
                    variant="ghost"
                    size="xs"
                    disabled
                    className="text-slate-400 opacity-60 cursor-not-allowed"
                    icon={Edit2}
                  >
                    Edit ({p.entries_count} postings)
                  </Button>
                </span>
              )
            ) : (
              <span title="Cannot edit a closed period. Reopen it first.">
                <Button
                  variant="ghost"
                  size="xs"
                  disabled
                  className="text-slate-400 opacity-60 cursor-not-allowed"
                  icon={Edit2}
                >
                  Edit
                </Button>
              </span>
            )}
            <Button
              variant="ghost"
              size="xs"
              className={p.status === 'open' ? 'text-amber-700 hover:bg-amber-50' : 'text-emerald-700 hover:bg-emerald-50'}
              icon={p.status === 'open' ? Lock : Unlock}
              loading={togglingId === p.id}
              onClick={() => handleToggleStatus(p)}
            >
              {p.status === 'open' ? 'Close & Lock' : 'Reopen Period'}
            </Button>
          </div>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Financial Periods & General Ledger Locking</h3>
          <p className="text-xs text-slate-500">
            Control accounting cutoff dates and transaction posting windows.
          </p>
        </div>
        {canWrite && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Open New Period
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search year or period..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} periods defined</span>
      </Toolbar>

      <DataTable columns={columns} data={filtered} keyField={(p) => p.id} pageSize={12} loading={loading} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingPeriod ? 'Edit Financial Period' : 'Open Financial Period'}
        subtitle={editingPeriod ? `Modify dates for FY${editingPeriod.fiscal_year} Period ${editingPeriod.period_no}` : 'Define fiscal calendar posting window'}
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Start Date" required>
              <Input
                type="date"
                value={startDate}
                onChange={(e) => handleStartDateChange(e.target.value)}
                required
              />
            </Field>

            <Field label="End Date" required>
              <Input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                required
              />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Fiscal Year" required>
              <Input
                type="number"
                value={fiscalYear}
                onChange={(e) => setFiscalYear(Number(e.target.value))}
                required
              />
            </Field>

            <Field label="Period Number (Auto-derived from Start Month)" required>
              <Input
                type="number"
                min={1}
                max={12}
                value={periodNo}
                disabled
                className="bg-slate-50 text-slate-500 cursor-not-allowed"
                readOnly
              />
            </Field>
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" type="button" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" loading={submitting}>
              {editingPeriod ? 'Save Changes' : 'Open Period'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
