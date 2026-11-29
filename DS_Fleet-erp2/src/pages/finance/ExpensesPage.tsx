import { useCallback, useEffect, useMemo, useState } from 'react';
import { Plus, Send, CheckCircle2, Edit, AlertCircle, Banknote, Award, Receipt, Trash2 } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDate, formatDateTime } from '@/lib/format';
import { getErrorMessage } from '@/lib/errorUtils';
import { getExceptionBadgeProps, isExceptionCoveredByControlFlags } from '@/lib/exceptionUtils';
import {
  costsApi,
  extractResults,
  type Expense,
  type ExpenseCategory,
  type DriverAdvance,
  type Incentive,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults as extractMdResults,
  type Vehicle,
  type Driver,
  type VendorLookupItem,
} from '@/lib/masterdataApi';
import {
  opsApi,
  extractResults as extractOpsResults,
  type Trip,
  type OperationException,
} from '@/lib/opsApi';
import { ExpenseModal } from '@/components/costs/ExpenseModal';
import { DriverAdvanceModal } from '@/components/costs/DriverAdvanceModal';
import { IncentiveModal } from '@/components/costs/IncentiveModal';

type ExpensesTab = 'expenses' | 'advances' | 'incentives';

const EXPENSE_STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Draft', value: 'draft' },
  { label: 'Submitted', value: 'submitted' },
  { label: 'Approved', value: 'approved' },
  { label: 'Reconciled', value: 'reconciled' },
  { label: 'Rejected', value: 'rejected' },
];

const ADVANCE_STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Open', value: 'open' },
  { label: 'Settled', value: 'settled' },
];

const INCENTIVE_STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Draft', value: 'draft' },
  { label: 'Submitted', value: 'submitted' },
  { label: 'Approved', value: 'approved' },
  { label: 'Rejected', value: 'rejected' },
];

export function ExpensesPage() {
  const { can } = useAuth();
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<ExpensesTab>('expenses');

  // Datasets
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [advances, setAdvances] = useState<DriverAdvance[]>([]);
  const [incentives, setIncentives] = useState<Incentive[]>([]);
  const [categories, setCategories] = useState<ExpenseCategory[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [exceptions, setExceptions] = useState<OperationException[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Common & tab-specific filters
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [tripFilter, setTripFilter] = useState('');
  const [driverFilter, setDriverFilter] = useState('');
  const [vehicleFilter, setVehicleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Modals
  const [expenseModalOpen, setExpenseModalOpen] = useState(false);
  const [expenseToEdit, setExpenseToEdit] = useState<Expense | null>(null);

  const [advanceModalOpen, setAdvanceModalOpen] = useState(false);

  const [incentiveModalOpen, setIncentiveModalOpen] = useState(false);
  const [incentiveToEdit, setIncentiveToEdit] = useState<Incentive | null>(null);

  const [actionBusyId, setActionBusyId] = useState<string | null>(null);

  // Load data
  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [expRes, advRes, incRes, catRes, tripRes, drvRes, vehRes, venRes, exRes] = await Promise.all([
        costsApi.expenses.list({ page_size: 200 }, signal),
        costsApi.driverAdvances.list({ page_size: 200 }, signal),
        costsApi.incentives.list({ page_size: 200 }, signal),
        costsApi.expenseCategories.list({ page_size: 100 }),
        opsApi.trips.list({ page_size: 200 }),
        masterdataApi.drivers.list({ page_size: 200 }),
        masterdataApi.vehicles.list({ page_size: 200 }),
        masterdataApi.vendors.lookup(),
        opsApi.exceptions.list({ source_module: 'expense', page_size: 200 }),
      ]);

      setExpenses(extractResults(expRes));
      setAdvances(extractResults(advRes));
      setIncentives(extractResults(incRes));
      setCategories(extractResults(catRes));
      setTrips(extractOpsResults(tripRes));
      setDrivers(extractMdResults(drvRes));
      setVehicles(extractMdResults(vehRes));
      setVendors(extractMdResults(venRes));
      setExceptions(extractOpsResults(exRes));
      setError(null);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError') {
        setError(getErrorMessage(err, 'Failed to load expense records.'));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData]);

  // Lookup maps
  const categoryMap = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);
  const tripMap = useMemo(() => new Map(trips.map((t) => [t.id, t])), [trips]);
  const driverMap = useMemo(() => new Map(drivers.map((d) => [d.id, d])), [drivers]);
  const vehicleMap = useMemo(() => new Map(vehicles.map((v) => [v.id, v])), [vehicles]);
  const vendorMap = useMemo(() => new Map(vendors.map((v) => [v.id, v])), [vendors]);

  // Map exceptions by source_entity_id
  const expenseExceptionsMap = useMemo(() => {
    const map = new Map<string, OperationException[]>();
    for (const ex of exceptions) {
      if (ex.source_entity_id) {
        const list = map.get(ex.source_entity_id) || [];
        list.push(ex);
        map.set(ex.source_entity_id, list);
      }
    }
    return map;
  }, [exceptions]);

  // Expense action handlers
  const handleSubmitExpense = async (id: string, expenseNo: string) => {
    if (!can('expenses:write')) return;
    setActionBusyId(id);
    try {
      const updated = await costsApi.expenses.submit(id);
      toast({
        type: 'success',
        title: 'Expense Submitted',
        description: `Expense ${expenseNo} has been submitted.`,
      });
      setExpenses((prev) => prev.map((e) => (e.id === id ? updated : e)));
      // Also reload advances in case this was linked to a driver advance
      costsApi.driverAdvances.list({ page_size: 200 }).then((res) => {
        setAdvances(extractResults(res));
      }).catch(() => {});
      // Refresh exceptions
      opsApi.exceptions.list({ source_module: 'expense', page_size: 200 }).then((res) => {
        setExceptions(extractOpsResults(res));
      }).catch(() => {});
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit expense.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  const handleReconcileExpense = async (id: string, expenseNo: string) => {
    if (!can('expenses:reconcile')) return;
    setActionBusyId(id);
    try {
      const updated = await costsApi.expenses.reconcile(id);
      toast({
        type: 'success',
        title: 'Expense Reconciled',
        description: `Expense ${expenseNo} has been reconciled.`,
      });
      setExpenses((prev) => prev.map((e) => (e.id === id ? updated : e)));
      // Also reload advances immediately in case this expense was linked to an advance
      costsApi.driverAdvances.list({ page_size: 200 }).then((res) => {
        setAdvances(extractResults(res));
      }).catch(() => {});
    } catch (err) {
      toast({
        type: 'error',
        title: 'Reconciliation Failed',
        description: getErrorMessage(err, 'Failed to reconcile expense.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  const handleDeleteExpense = async (id: string, expenseNo: string) => {
    if (!can('expenses:write')) return;
    if (!window.confirm(`Are you sure you want to delete draft expense ${expenseNo}?`)) {
      return;
    }
    setActionBusyId(id);
    try {
      await costsApi.expenses.delete(id);
      toast({
        type: 'success',
        title: 'Expense Deleted',
        description: `Expense ${expenseNo} has been deleted.`,
      });
      setExpenses((prev) => prev.filter((e) => e.id !== id));
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Delete Failed',
        description: getErrorMessage(err, 'Failed to delete expense.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  // Advance action handlers
  const handleSettleAdvance = async (id: string, advanceNo: string) => {
    if (!can('expenses:reconcile')) return;
    setActionBusyId(id);
    try {
      const updated = await costsApi.driverAdvances.settle(id);
      const remaining = updated.remaining_balance != null ? formatCurrency(parseFloat(updated.remaining_balance)) : formatCurrency(0);
      toast({
        type: 'success',
        title: 'Advance Settled',
        description: `Driver advance ${advanceNo} settled. Remaining balance: ${remaining}.`,
      });
      setAdvances((prev) => prev.map((a) => (a.id === id ? updated : a)));
    } catch (err) {
      toast({
        type: 'error',
        title: 'Settlement Failed',
        description: getErrorMessage(err, 'Failed to settle driver advance.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  // Incentive action handlers
  const handleSubmitIncentive = async (id: string) => {
    if (!can('incentives:write')) return;
    setActionBusyId(id);
    try {
      const updated = await costsApi.incentives.submit(id);
      toast({
        type: 'success',
        title: 'Incentive Submitted',
        description: `Driver incentive has been submitted successfully.`,
      });
      setIncentives((prev) => prev.map((inc) => (inc.id === id ? updated : inc)));
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit driver incentive.'),
      });
    } finally {
      setActionBusyId(null);
    }
  };

  // Filtered lists
  const filteredExpenses = useMemo(() => {
    return expenses.filter((item) => {
      if (categoryFilter && item.expense_category !== categoryFilter) return false;
      if (tripFilter && item.trip !== tripFilter) return false;
      if (driverFilter && item.driver !== driverFilter) return false;
      if (vehicleFilter && item.vehicle !== vehicleFilter) return false;
      if (statusFilter && item.status !== statusFilter) return false;

      if (search.trim()) {
        const q = search.toLowerCase();
        const expNo = item.expense_no?.toLowerCase() || '';
        const catName = categoryMap.get(item.expense_category)?.name?.toLowerCase() || '';
        const tNo = (item.trip ? tripMap.get(item.trip)?.trip_no : '')?.toLowerCase() || '';
        const dName = (item.driver ? driverMap.get(item.driver)?.full_name : '')?.toLowerCase() || '';
        const vUnit = (item.vehicle ? vehicleMap.get(item.vehicle)?.unit_no : '')?.toLowerCase() || '';
        const desc = item.description?.toLowerCase() || '';
        const rNo = item.receipt_no?.toLowerCase() || '';

        if (
          !expNo.includes(q) &&
          !catName.includes(q) &&
          !tNo.includes(q) &&
          !dName.includes(q) &&
          !vUnit.includes(q) &&
          !desc.includes(q) &&
          !rNo.includes(q)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [expenses, categoryFilter, tripFilter, driverFilter, vehicleFilter, statusFilter, search, categoryMap, tripMap, driverMap, vehicleMap]);

  const filteredAdvances = useMemo(() => {
    return advances.filter((item) => {
      if (driverFilter && item.driver !== driverFilter) return false;
      if (tripFilter && item.trip !== tripFilter) return false;
      if (statusFilter && item.status !== statusFilter) return false;

      if (search.trim()) {
        const q = search.toLowerCase();
        const advNo = item.advance_no?.toLowerCase() || '';
        const dName = (item.driver ? driverMap.get(item.driver)?.full_name : '')?.toLowerCase() || '';
        const tNo = (item.trip ? tripMap.get(item.trip)?.trip_no : '')?.toLowerCase() || '';

        if (!advNo.includes(q) && !dName.includes(q) && !tNo.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [advances, driverFilter, tripFilter, statusFilter, search, driverMap, tripMap]);

  const filteredIncentives = useMemo(() => {
    return incentives.filter((item) => {
      if (driverFilter && item.driver !== driverFilter) return false;
      if (tripFilter && item.trip !== tripFilter) return false;
      if (statusFilter && item.status !== statusFilter) return false;

      if (search.trim()) {
        const q = search.toLowerCase();
        const dName = (item.driver ? driverMap.get(item.driver)?.full_name : '')?.toLowerCase() || '';
        const tNo = (item.trip ? tripMap.get(item.trip)?.trip_no : '')?.toLowerCase() || '';
        const type = item.incentive_type?.toLowerCase() || '';

        if (!dName.includes(q) && !tNo.includes(q) && !type.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [incentives, driverFilter, tripFilter, statusFilter, search, driverMap, tripMap]);

  const totalExpenseAmount = useMemo(
    () => filteredExpenses.reduce((sum, e) => sum + (parseFloat(String(e.amount)) || 0), 0),
    [filteredExpenses],
  );

  const activeListedExceptionsCount = useMemo(() => {
    const filteredIds = new Set(filteredExpenses.map((e) => e.id));
    return exceptions.filter(
      (ex) => ex.status === 'open' && ex.source_entity_id && filteredIds.has(ex.source_entity_id)
    ).length;
  }, [filteredExpenses, exceptions]);

  const totalAdvanceIssued = useMemo(
    () => filteredAdvances.reduce((sum, a) => sum + (parseFloat(String(a.amount)) || 0), 0),
    [filteredAdvances],
  );

  const totalAdvanceSettled = useMemo(
    () => filteredAdvances.reduce((sum, a) => sum + (parseFloat(String(a.settled_amount)) || 0), 0),
    [filteredAdvances],
  );

  const totalIncentiveAmount = useMemo(
    () => filteredIncentives.reduce((sum, i) => sum + (parseFloat(String(i.amount)) || 0), 0),
    [filteredIncentives],
  );

  // Column definitions for Expenses
  const expenseColumns: Column<Expense>[] = [
    {
      key: 'expense_no',
      header: 'Expense No',
      sortable: true,
      accessor: (r) => r.expense_no,
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {r.expense_no}
        </span>
      ),
    },
    {
      key: 'expense_date',
      header: 'Date',
      sortable: true,
      accessor: (r) => r.expense_date,
      render: (r) => (
        <span className="text-slate-600 text-xs">
          {formatDate(r.expense_date, 'short')}
        </span>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      render: (r) => {
        const cat = categoryMap.get(r.expense_category);
        return (
          <span className="font-medium text-slate-800 text-xs">
            {cat?.name || 'Expense'}
          </span>
        );
      },
    },
    {
      key: 'amount',
      header: 'Amount',
      align: 'right',
      sortable: true,
      accessor: (r) => parseFloat(String(r.amount)) || 0,
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {formatCurrency(r.amount)}
        </span>
      ),
    },
    {
      key: 'trip',
      header: 'Trip',
      render: (r) => {
        if (!r.trip) return <span className="text-slate-400">—</span>;
        const t = tripMap.get(r.trip);
        return (
          <span className="font-mono text-xs text-brand-700 font-medium">
            {t?.trip_no || 'Trip'}
          </span>
        );
      },
    },
    {
      key: 'driver',
      header: 'Driver',
      nowrap: true,
      render: (r) => {
        if (!r.driver) return <span className="text-slate-400">—</span>;
        const d = driverMap.get(r.driver);
        return <span className="text-slate-700 text-xs whitespace-nowrap">{d?.full_name || 'Driver'}</span>;
      },
    },
    {
      key: 'vehicle',
      header: 'Vehicle',
      nowrap: true,
      render: (r) => {
        if (!r.vehicle) return <span className="text-slate-400">—</span>;
        const v = vehicleMap.get(r.vehicle);
        return <span className="text-slate-700 text-xs font-mono font-medium whitespace-nowrap">{v?.unit_no || (r as any).vehicle_unit_no || 'Vehicle'}</span>;
      },
    },
    {
      key: 'vendor',
      header: 'Vendor',
      render: (r) => {
        if (!r.vendor) return <span className="text-slate-400">—</span>;
        const v = vendorMap.get(r.vendor);
        return <span className="text-slate-600 text-xs">{v?.name || 'Vendor'}</span>;
      },
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'control_flags',
      header: 'Control Flags & Exceptions',
      width: '260px',
      render: (r) => {
        const itemExceptions = expenseExceptionsMap.get(r.id) || [];
        const flags = Array.isArray(r.control_flags) ? r.control_flags : [];
        const isDateOutside = Boolean(
          r.is_date_outside_trip_window ||
          flags.includes('date_outside_trip_window')
        );
        const visibleExceptions = itemExceptions.filter(
          (ex) => !isExceptionCoveredByControlFlags(ex.exception_type, flags)
        );
        const otherFlags = flags.filter((f) => f !== 'date_outside_trip_window');
        if (visibleExceptions.length === 0 && !isDateOutside && otherFlags.length === 0) return <span className="text-slate-400 text-xs">—</span>;

        return (
          <div className="flex flex-wrap gap-1 min-w-[220px]">
            {isDateOutside && (
              <Badge
                tone="warning"
                className="font-semibold text-[10.5px]"
                title="Expense date is outside the departure and delivery window"
              >
                <AlertCircle size={11} className="shrink-0 mr-0.5 inline" />
                Date outside trip window
              </Badge>
            )}
            {otherFlags.map((flag) => (
              <Badge
                key={flag}
                tone="warning"
                className="font-semibold text-[10.5px]"
                title={flag}
              >
                <AlertCircle size={11} className="shrink-0 mr-0.5 inline" />
                {flag}
              </Badge>
            ))}
            {visibleExceptions.map((ex) => {
              const badge = getExceptionBadgeProps(ex.exception_type);
              return (
                <Badge
                  key={ex.id}
                  tone={badge.tone}
                  className="font-semibold text-[10.5px]"
                  title={badge.description}
                >
                  <AlertCircle size={11} className="shrink-0 mr-0.5 inline" />
                  {badge.label}
                </Badge>
              );
            })}
          </div>
        );
      },
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (r) => {
        const isDraft = r.status === 'draft';
        const isApproved = r.status === 'approved';
        const isBusy = actionBusyId === r.id;

        return (
          <div className="flex items-center justify-end gap-1.5">
            {isDraft && can('expenses:write') && (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setExpenseToEdit(r);
                    setExpenseModalOpen(true);
                  }}
                  title="Edit Draft Expense"
                >
                  <Edit size={13} />
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => handleSubmitExpense(r.id, r.expense_no)}
                  title="Submit Expense"
                >
                  <Send size={12} className="mr-1" />
                  Submit
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => handleDeleteExpense(r.id, r.expense_no)}
                  title="Delete Draft Expense"
                  className="text-rose-600 hover:text-rose-700 hover:bg-rose-50"
                >
                  <Trash2 size={13} />
                </Button>
              </>
            )}

            {isApproved && can('expenses:reconcile') && (
              <Button
                variant="secondary"
                size="sm"
                disabled={isBusy}
                onClick={() => handleReconcileExpense(r.id, r.expense_no)}
                title="Reconcile Expense"
              >
                <CheckCircle2 size={12} className="mr-1 text-emerald-600" />
                Reconcile
              </Button>
            )}
          </div>
        );
      },
    },
  ];

  // Column definitions for Driver Advances
  const advanceColumns: Column<DriverAdvance>[] = [
    {
      key: 'advance_no',
      header: 'Advance No',
      sortable: true,
      accessor: (r) => r.advance_no,
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {r.advance_no}
        </span>
      ),
    },
    {
      key: 'issued_at',
      header: 'Issued Date',
      sortable: true,
      accessor: (r) => r.issued_at,
      render: (r) => (
        <span className="text-slate-600 text-xs">
          {formatDateTime(r.issued_at)}
        </span>
      ),
    },
    {
      key: 'driver',
      header: 'Driver',
      render: (r) => {
        const d = driverMap.get(r.driver);
        return <span className="font-medium text-slate-800 text-xs">{d?.full_name || 'Driver'}</span>;
      },
    },
    {
      key: 'trip',
      header: 'Trip',
      render: (r) => {
        if (!r.trip) return <span className="text-slate-400 text-xs">Unlinked</span>;
        const t = tripMap.get(r.trip);
        return (
          <span className="font-mono text-xs text-brand-700 font-medium">
            {t?.trip_no || 'Trip'}
          </span>
        );
      },
    },
    {
      key: 'amount',
      header: 'Disbursed',
      align: 'right',
      sortable: true,
      accessor: (r) => parseFloat(String(r.amount)) || 0,
      render: (r) => (
        <span className="font-semibold text-brand-950 font-mono text-xs">
          {formatCurrency(r.amount)}
        </span>
      ),
    },
    {
      key: 'settled_amount',
      header: 'Settled',
      align: 'right',
      sortable: true,
      accessor: (r) => parseFloat(String(r.settled_amount)) || 0,
      render: (r) => (
        <span className="font-mono text-xs text-emerald-700">
          {formatCurrency(r.settled_amount)}
        </span>
      ),
    },
    {
      key: 'balance',
      header: 'Remaining Balance',
      align: 'right',
      render: (r) => {
        const bal = parseFloat(String(r.amount)) - parseFloat(String(r.settled_amount));
        return (
          <span className={`font-mono text-xs font-semibold ${bal > 0 ? 'text-amber-700' : 'text-slate-500'}`}>
            {formatCurrency(bal)}
          </span>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (r) => {
        const isOpen = r.status === 'open';
        const isBusy = actionBusyId === r.id;

        return (
          <div className="flex items-center justify-end gap-1.5">
            {isOpen && can('expenses:reconcile') && (
              <Button
                variant="secondary"
                size="sm"
                disabled={isBusy}
                onClick={() => handleSettleAdvance(r.id, r.advance_no)}
                title="Settle Driver Advance (reconcile remaining balance)"
              >
                <CheckCircle2 size={12} className="mr-1 text-emerald-600" />
                Settle
              </Button>
            )}
          </div>
        );
      },
    },
  ];

  // Column definitions for Incentives
  const incentiveColumns: Column<Incentive>[] = [
    {
      key: 'incentive_date',
      header: 'Date',
      sortable: true,
      accessor: (r) => r.incentive_date,
      render: (r) => (
        <span className="text-slate-600 text-xs">
          {formatDate(r.incentive_date, 'short')}
        </span>
      ),
    },
    {
      key: 'driver',
      header: 'Driver',
      render: (r) => {
        const d = driverMap.get(r.driver);
        return <span className="font-medium text-slate-800 text-xs">{d?.full_name || 'Driver'}</span>;
      },
    },
    {
      key: 'trip',
      header: 'Trip',
      render: (r) => {
        if (!r.trip) return <span className="text-slate-400 text-xs">—</span>;
        const t = tripMap.get(r.trip);
        return (
          <span className="font-mono text-xs text-brand-700 font-medium">
            {t?.trip_no || 'Trip'}
          </span>
        );
      },
    },
    {
      key: 'incentive_type',
      header: 'Incentive Type',
      render: (r) => (
        <Badge tone="info" className="capitalize text-[10.5px]">
          {r.incentive_type.replace(/_/g, ' ')}
        </Badge>
      ),
    },
    {
      key: 'amount',
      header: 'Amount',
      align: 'right',
      sortable: true,
      accessor: (r) => parseFloat(String(r.amount)) || 0,
      render: (r) => (
        <span className="font-semibold text-emerald-800 font-mono text-xs">
          {formatCurrency(r.amount)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (r) => {
        const isDraft = r.status === 'draft';
        const isBusy = actionBusyId === r.id;

        return (
          <div className="flex items-center justify-end gap-1.5">
            {isDraft && can('incentives:write') && (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setIncentiveToEdit(r);
                    setIncentiveModalOpen(true);
                  }}
                  title="Edit Draft Incentive"
                >
                  <Edit size={13} />
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => handleSubmitIncentive(r.id)}
                  title="Submit Incentive"
                >
                  <Send size={12} className="mr-1" />
                  Submit
                </Button>
              </>
            )}
          </div>
        );
      },
    },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHeader
        title="Fleet Costs & Operational Expenses"
        breadcrumbs={[{ label: 'Finance' }, { label: 'Expenses' }]}
        description="Comprehensive expense records, driver disbursements, and operational bonuses."
        actions={
          <div className="flex items-center gap-2">
            {activeTab === 'expenses' && can('expenses:write') && (
              <Button
                variant="primary"
                icon={Plus}
                onClick={() => {
                  setExpenseToEdit(null);
                  setExpenseModalOpen(true);
                }}
              >
                Record Expense
              </Button>
            )}

            {activeTab === 'advances' && can('advances:write') && (
              <Button
                variant="primary"
                icon={Banknote}
                onClick={() => setAdvanceModalOpen(true)}
              >
                Issue Advance
              </Button>
            )}

            {activeTab === 'incentives' && can('incentives:write') && (
              <Button
                variant="primary"
                icon={Award}
                onClick={() => {
                  setIncentiveToEdit(null);
                  setIncentiveModalOpen(true);
                }}
              >
                Award Incentive
              </Button>
            )}
          </div>
        }
      />

      {/* Navigation Tabs */}
      <div className="border-b border-slate-200">
        <nav className="flex space-x-6" aria-label="Tabs">
          <button
            onClick={() => setActiveTab('expenses')}
            className={`py-3 px-1 border-b-2 font-medium text-sm flex items-center gap-2 transition-colors ${
              activeTab === 'expenses'
                ? 'border-brand-600 text-brand-900 font-semibold'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            <Receipt size={16} />
            Operational Expenses ({expenses.length})
          </button>

          <button
            onClick={() => setActiveTab('advances')}
            className={`py-3 px-1 border-b-2 font-medium text-sm flex items-center gap-2 transition-colors ${
              activeTab === 'advances'
                ? 'border-brand-600 text-brand-900 font-semibold'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            <Banknote size={16} />
            Driver Cash Advances ({advances.length})
          </button>

          <button
            onClick={() => setActiveTab('incentives')}
            className={`py-3 px-1 border-b-2 font-medium text-sm flex items-center gap-2 transition-colors ${
              activeTab === 'incentives'
                ? 'border-brand-600 text-brand-900 font-semibold'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            <Award size={16} />
            Driver Incentives ({incentives.length})
          </button>
        </nav>
      </div>

      {/* KPI Highlights Bar */}
      {activeTab === 'expenses' && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Total Incurred</span>
            <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
              {formatCurrency(totalExpenseAmount)}
            </span>
          </div>
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Filtered Volume</span>
            <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
              {filteredExpenses.length} records
            </span>
          </div>
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Active Exceptions</span>
            <span className="text-lg font-bold text-amber-700 font-mono mt-0.5 block">
              {activeListedExceptionsCount} alerts
            </span>
          </div>
        </div>
      )}

      {activeTab === 'advances' && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Total Disbursed</span>
            <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
              {formatCurrency(totalAdvanceIssued)}
            </span>
          </div>
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Settled with Expenses</span>
            <span className="text-lg font-bold text-emerald-700 font-mono mt-0.5 block">
              {formatCurrency(totalAdvanceSettled)}
            </span>
          </div>
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Outstanding Balance</span>
            <span className="text-lg font-bold text-amber-700 font-mono mt-0.5 block">
              {formatCurrency(totalAdvanceIssued - totalAdvanceSettled)}
            </span>
          </div>
        </div>
      )}

      {activeTab === 'incentives' && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Total Bonuses Awarded</span>
            <span className="text-lg font-bold text-emerald-800 font-mono mt-0.5 block">
              {formatCurrency(totalIncentiveAmount)}
            </span>
          </div>
          <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
            <span className="text-xs text-slate-400 font-medium block">Incentives Count</span>
            <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
              {filteredIncentives.length} rewards
            </span>
          </div>
        </div>
      )}

      {/* Toolbar / Filters */}
      <Toolbar className="flex flex-wrap items-center gap-3">
        <SearchInput
          placeholder={
            activeTab === 'expenses'
              ? 'Search expense no, description, receipt...'
              : activeTab === 'advances'
                ? 'Search advance no, driver...'
                : 'Search driver, trip, incentive type...'
          }
          value={search}
          onChange={setSearch}
          className="w-64"
        />

        {activeTab === 'expenses' && (
          <Select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="w-44"
            options={[
              { label: 'All Categories', value: '' },
              ...categories.map((c) => ({ label: c.name, value: c.id })),
            ]}
          />
        )}

        <Select
          value={driverFilter}
          onChange={(e) => setDriverFilter(e.target.value)}
          className="w-44"
          options={[
            { label: 'All Drivers', value: '' },
            ...drivers.map((d) => ({ label: d.full_name, value: d.id })),
          ]}
        />

        <Select
          value={tripFilter}
          onChange={(e) => setTripFilter(e.target.value)}
          className="w-44"
          options={[
            { label: 'All Trips', value: '' },
            ...trips.map((t) => ({ label: t.trip_no, value: t.id })),
          ]}
        />

        {activeTab === 'expenses' && (
          <Select
            value={vehicleFilter}
            onChange={(e) => setVehicleFilter(e.target.value)}
            className="w-40"
            options={[
              { label: 'All Vehicles', value: '' },
              ...vehicles.map((v) => ({ label: v.unit_no, value: v.id })),
            ]}
          />
        )}

        <Select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="w-36"
          options={
            activeTab === 'expenses'
              ? EXPENSE_STATUS_OPTIONS
              : activeTab === 'advances'
                ? ADVANCE_STATUS_OPTIONS
                : INCENTIVE_STATUS_OPTIONS
          }
        />
      </Toolbar>

      {/* Error state */}
      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
          {error}
        </div>
      )}

      {/* Tab Data Table */}
      {activeTab === 'expenses' && (
        <DataTable<Expense>
          columns={expenseColumns}
          data={filteredExpenses}
          keyField={(item) => item.id}
          loading={loading}
          emptyTitle="No operational expenses recorded"
          emptyDescription="No expenses match the current filter criteria."
        />
      )}

      {activeTab === 'advances' && (
        <DataTable<DriverAdvance>
          columns={advanceColumns}
          data={filteredAdvances}
          keyField={(item) => item.id}
          loading={loading}
          emptyTitle="No driver advances issued"
          emptyDescription="No driver advances match the current filter criteria."
        />
      )}

      {activeTab === 'incentives' && (
        <DataTable<Incentive>
          columns={incentiveColumns}
          data={filteredIncentives}
          keyField={(item) => item.id}
          loading={loading}
          emptyTitle="No driver incentives awarded"
          emptyDescription="No driver incentives match the current filter criteria."
        />
      )}

      {/* Modals */}
      <ExpenseModal
        open={expenseModalOpen}
        onClose={() => {
          setExpenseModalOpen(false);
          setExpenseToEdit(null);
        }}
        onSuccess={(saved) => {
          toast({
            type: 'success',
            title: expenseToEdit ? 'Expense Updated' : 'Expense Recorded',
            description: `Expense ${saved.expense_no} saved successfully.`,
          });
          loadData();
        }}
        expenseToEdit={expenseToEdit}
      />

      <DriverAdvanceModal
        open={advanceModalOpen}
        onClose={() => setAdvanceModalOpen(false)}
        onSuccess={(saved) => {
          toast({
            type: 'success',
            title: 'Advance Issued',
            description: `Driver advance ${saved.advance_no} issued successfully.`,
          });
          loadData();
        }}
      />

      <IncentiveModal
        open={incentiveModalOpen}
        onClose={() => {
          setIncentiveModalOpen(false);
          setIncentiveToEdit(null);
        }}
        onSuccess={() => {
          toast({
            type: 'success',
            title: incentiveToEdit ? 'Incentive Updated' : 'Incentive Created',
            description: 'Driver incentive saved successfully.',
          });
          loadData();
        }}
        incentiveToEdit={incentiveToEdit}
      />
    </div>
  );
}

export default ExpensesPage;
