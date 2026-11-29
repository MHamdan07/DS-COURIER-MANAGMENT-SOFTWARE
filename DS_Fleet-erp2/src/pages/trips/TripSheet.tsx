import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ArrowRight, Clock, Gauge, Printer,
  Route as RouteIcon, Truck, UserRound, AlertTriangle, ShieldCheck,
  Plus, Receipt, Fuel, Send, Coins, Award, CheckCircle2, XCircle, Edit2, Compass, Trash2,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { EmptyState } from '@/components/ui/EmptyState';
import { Field, Input, Textarea } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDateTime, formatDate } from '@/lib/utils';
import { formatCurrency } from '@/lib/format';
import { getErrorMessage, isPermissionError } from '@/lib/errorUtils';
import { getExceptionBadgeProps, isExceptionCoveredByControlFlags } from '@/lib/exceptionUtils';
import {
  opsApi,
  extractResults,
  type Trip,
  type TripEvent,
  type OperationException,
  type Job,
} from '@/lib/opsApi';
import {
  masterdataApi,
  type Vehicle,
  type Driver,
} from '@/lib/masterdataApi';
import {
  costsApi,
  extractResults as extractCostResults,
  type FuelTransaction,
  type Expense,
  type ExpenseCategory,
  type DriverAdvance,
  type Incentive,
} from '@/lib/costsApi';
import { FuelModal } from '@/components/costs/FuelModal';
import { ExpenseModal } from '@/components/costs/ExpenseModal';
import { DriverAdvanceModal } from '@/components/costs/DriverAdvanceModal';
import { IncentiveModal } from '@/components/costs/IncentiveModal';
import { TripReplayModal } from './TripReplayModal';
import { useAutoRefresh } from '@/lib/useAutoRefresh';

const TRIP_PROGRESS_STEPS = [
  { key: 'dispatched', label: 'Dispatched' },
  { key: 'started', label: 'Started' },
  { key: 'in_transit', label: 'In Transit' },
  { key: 'arrived', label: 'Arrived' },
  { key: 'delivered', label: 'Delivered' },
  { key: 'return_closed', label: 'Return Closed' },
  { key: 'verified', label: 'Verified' },
  { key: 'financially_closed', label: 'Financially Closed' },
] as const;

export function TripSheet() {
  const { id = '' } = useParams();
  const { can } = useAuth();
  const toast = useToast();

  const [trip, setTrip] = useState<Trip | null>(null);
  const [events, setEvents] = useState<TripEvent[]>([]);
  const [exceptions, setExceptions] = useState<OperationException[]>([]);
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [trailer, setTrailer] = useState<Vehicle | null>(null);
  const [driver, setDriver] = useState<Driver | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [financialCloseError, setFinancialCloseError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Costs state
  const [fuelRecords, setFuelRecords] = useState<FuelTransaction[]>([]);
  const [expenseRecords, setExpenseRecords] = useState<Expense[]>([]);
  const [advanceRecords, setAdvanceRecords] = useState<DriverAdvance[]>([]);
  const [incentiveRecords, setIncentiveRecords] = useState<Incentive[]>([]);
  const [expenseCategories, setExpenseCategories] = useState<ExpenseCategory[]>([]);
  const [showFuelModal, setShowFuelModal] = useState(false);
  const [showExpenseModal, setShowExpenseModal] = useState(false);
  const [editingExpense, setEditingExpense] = useState<Expense | null>(null);
  const [showAdvanceModal, setShowAdvanceModal] = useState(false);
  const [showIncentiveModal, setShowIncentiveModal] = useState(false);
  const [editingIncentive, setEditingIncentive] = useState<Incentive | null>(null);
  const [costActionBusyId, setCostActionBusyId] = useState<string | null>(null);
  const [showReplayModal, setShowReplayModal] = useState(false);

  // Modal: Record Reading
  const [showReadingModal, setShowReadingModal] = useState(false);
  const [readingType, setReadingType] = useState<'start_odometer' | 'end_odometer'>('start_odometer');
  const [readingValue, setReadingValue] = useState('');
  const [overrideReason, setOverrideReason] = useState('');
  const [isOverrideMode, setIsOverrideMode] = useState(false);
  const [readingDirty, setReadingDirty] = useState(false);
  const [readingError, setReadingError] = useState<string | null>(null);
  const [isForbidden, setIsForbidden] = useState(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    if (!id) return;
    setLoading(true);
    setIsForbidden(false);
    try {
      const [tripData, eventsData, exRes, fuelRes, expRes, catRes, advRes, incRes] = await Promise.all([
        opsApi.trips.get(id, signal),
        opsApi.trips.getEvents(id, signal).catch(() => []),
        opsApi.exceptions.list({ trip: id, page_size: 50 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.fuel.list({ trip: id, page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.expenses.list({ trip: id, page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.expenseCategories.list({ page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.driverAdvances.list({ trip: id, page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
        costsApi.incentives.list({ trip: id, page_size: 100 }, signal).catch(() => ({ count: 0, results: [] })),
      ]);

      setTrip(tripData);
      setEvents(eventsData || []);
      setExceptions(extractResults(exRes).filter((e: any) => e.trip === id || (e as any).trip_id === id));
      setFuelRecords(extractCostResults(fuelRes).filter((f) => f.trip === id));
      setExpenseRecords(extractCostResults(expRes).filter((e) => e.trip === id));
      setExpenseCategories(extractCostResults(catRes));
      setAdvanceRecords(extractCostResults(advRes).filter((a) => a.trip === id));
      setIncentiveRecords(extractCostResults(incRes).filter((i) => i.trip === id));

      // Fetch linked job, vehicle, trailer, and driver
      if (tripData.job) {
        opsApi.jobs.get(tripData.job, signal).then(setJob).catch(() => {});
      }
      if (tripData.vehicle) {
        masterdataApi.vehicles.get(tripData.vehicle).then(setVehicle).catch(() => {});
      }
      if (tripData.trailer) {
        masterdataApi.vehicles.get(tripData.trailer).then(setTrailer).catch(() => {});
      } else {
        setTrailer(null);
      }
      if (tripData.driver) {
        masterdataApi.drivers.get(tripData.driver).then(setDriver).catch(() => {});
      } else {
        setDriver(null);
      }

      setError(null);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError') {
        if (isPermissionError(err)) {
          setIsForbidden(true);
          setError("You don't have access to this area");
        } else {
          setError(getErrorMessage(err, 'Failed to load trip sheet.'));
        }
      }
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
  }, [load]);

  // Auto-refresh: 45s interval, pause if any modal is open, trigger on window focus
  useAutoRefresh({
    onRefresh: () => load(),
    intervalMs: 45000,
    isPaused:
      showFuelModal ||
      showExpenseModal ||
      showAdvanceModal ||
      showIncentiveModal ||
      showReadingModal ||
      showReplayModal ||
      busy,
  });

  // Costs submission handlers
  const handleSubmitFuel = async (fuelId: string, fuelNo: string) => {
    if (!can('fuel:write')) return;
    setCostActionBusyId(fuelId);
    try {
      const updated = await costsApi.fuel.submit(fuelId);
      toast({
        type: 'success',
        title: 'Fuel Submitted',
        description: `Fuel record ${fuelNo} submitted successfully.`,
      });
      setFuelRecords((prev) => prev.map((f) => (f.id === fuelId ? updated : f)));
      opsApi.exceptions.list({ trip: id, page_size: 50 }).then((res) => {
        setExceptions(extractResults(res).filter((e: any) => e.trip === id || (e as any).trip_id === id));
      }).catch(() => {});
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit fuel record.'),
      });
    } finally {
      setCostActionBusyId(null);
    }
  };

  const handleSubmitExpense = async (expId: string, expNo: string) => {
    if (!can('expenses:write')) return;
    setCostActionBusyId(expId);
    try {
      const updated = await costsApi.expenses.submit(expId);
      toast({
        type: 'success',
        title: 'Expense Submitted',
        description: `Expense ${expNo} submitted successfully.`,
      });
      setExpenseRecords((prev) => prev.map((e) => (e.id === expId ? updated : e)));
      opsApi.exceptions.list({ trip: id, page_size: 50 }).then((res) => {
        setExceptions(extractResults(res).filter((e: any) => e.trip === id || (e as any).trip_id === id));
      }).catch(() => {});
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit expense.'),
      });
    } finally {
      setCostActionBusyId(null);
    }
  };

  const handleDeleteExpense = async (expId: string, expNo: string) => {
    if (!can('expenses:write')) return;
    if (!window.confirm(`Are you sure you want to delete draft expense ${expNo}?`)) {
      return;
    }
    setCostActionBusyId(expId);
    try {
      await costsApi.expenses.delete(expId);
      toast({
        type: 'success',
        title: 'Expense Deleted',
        description: `Expense ${expNo} has been deleted.`,
      });
      setExpenseRecords((prev) => prev.filter((e) => e.id !== expId));
      void load();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Delete Failed',
        description: getErrorMessage(err, 'Failed to delete expense.'),
      });
    } finally {
      setCostActionBusyId(null);
    }
  };

  const handleSettleAdvance = async (advId: string, advNo: string) => {
    if (!can('expenses:reconcile')) return;
    setCostActionBusyId(advId);
    try {
      const updated = await costsApi.driverAdvances.settle(advId);
      toast({
        type: 'success',
        title: 'Advance Settled',
        description: `Advance ${advNo} settled. Remaining balance: ${formatCurrency(updated.remaining_balance || 0)}.`,
      });
      setAdvanceRecords((prev) => prev.map((a) => (a.id === advId ? updated : a)));
    } catch (err) {
      toast({
        type: 'error',
        title: 'Settlement Failed',
        description: getErrorMessage(err, 'Failed to settle advance.'),
      });
    } finally {
      setCostActionBusyId(null);
    }
  };

  const handleSubmitIncentive = async (incId: string) => {
    if (!can('incentives:write')) return;
    setCostActionBusyId(incId);
    try {
      const updated = await costsApi.incentives.submit(incId);
      toast({
        type: 'success',
        title: 'Incentive Submitted',
        description: 'Driver incentive submitted successfully.',
      });
      setIncentiveRecords((prev) => prev.map((i) => (i.id === incId ? updated : i)));
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit incentive.'),
      });
    } finally {
      setCostActionBusyId(null);
    }
  };

  const totalLitres = useMemo(() => {
    return fuelRecords.reduce((sum, f) => sum + (parseFloat(String(f.litres)) || 0), 0);
  }, [fuelRecords]);

  const totalFuelCost = useMemo(() => {
    return fuelRecords.reduce((sum, f) => sum + (parseFloat(String(f.total_cost)) || 0), 0);
  }, [fuelRecords]);

  const totalExpenseCost = useMemo(() => {
    return expenseRecords.reduce((sum, e) => sum + (parseFloat(String(e.amount)) || 0), 0);
  }, [expenseRecords]);

  const totalAdvancesCost = useMemo(() => {
    return advanceRecords.reduce((sum, a) => sum + (parseFloat(String(a.amount)) || 0), 0);
  }, [advanceRecords]);

  const totalIncentivesCost = useMemo(() => {
    return incentiveRecords.reduce((sum, i) => sum + (parseFloat(String(i.amount)) || 0), 0);
  }, [incentiveRecords]);

  const totalTripCost = totalFuelCost + totalExpenseCost + totalIncentivesCost;

  const categoryMap = useMemo(() => {
    return new Map(expenseCategories.map((c) => [c.id, c.name]));
  }, [expenseCategories]);

  // 5 exact backend financial-close guards
  const outstandingFuel = useMemo(
    () => fuelRecords.filter((f) => f.status === 'draft' || f.status === 'submitted'),
    [fuelRecords]
  );
  const outstandingExpenses = useMemo(
    () => expenseRecords.filter((e) => e.status === 'draft' || e.status === 'submitted'),
    [expenseRecords]
  );
  const outstandingIncentives = useMemo(
    () => incentiveRecords.filter((i) => i.status === 'draft' || i.status === 'submitted'),
    [incentiveRecords]
  );
  const openAdvances = useMemo(
    () => advanceRecords.filter((a) => a.status === 'open'),
    [advanceRecords]
  );
  const isJobInvoiced = job?.status === 'invoiced';

  const financialCloseBlockers = useMemo(() => {
    const list: string[] = [];
    if (!isJobInvoiced) {
      list.push(`Linked job must be invoiced (currently: ${job ? job.status : 'pending'})`);
    }
    if (outstandingFuel.length > 0) {
      list.push(`${outstandingFuel.length} fuel transaction(s) pending approval`);
    }
    if (outstandingExpenses.length > 0) {
      list.push(`${outstandingExpenses.length} expense(s) pending approval`);
    }
    if (outstandingIncentives.length > 0) {
      list.push(`${outstandingIncentives.length} driver incentive(s) pending approval`);
    }
    if (openAdvances.length > 0) {
      list.push(`${openAdvances.length} open driver advance(s) must be settled`);
    }
    return list;
  }, [isJobInvoiced, job, outstandingFuel, outstandingExpenses, outstandingIncentives, openAdvances]);

  const canFinanciallyClose = financialCloseBlockers.length === 0;

  // Determine single next valid action
  const nextAction = (() => {
    if (!trip) return null;
    switch (trip.status) {
      case 'created':
      case 'dispatched':
        return {
          targetStatus: 'started' as const,
          label: 'Start Trip',
          requiresPermission: 'trips:write' as const,
        };
      case 'started':
        return {
          targetStatus: 'in_transit' as const,
          label: 'Mark In Transit',
          requiresPermission: 'trips:write' as const,
        };
      case 'in_transit':
        return {
          targetStatus: 'arrived' as const,
          label: 'Mark Arrived',
          requiresPermission: 'trips:write' as const,
        };
      case 'arrived':
        return {
          targetStatus: 'delivered' as const,
          label: 'Mark Delivered',
          requiresPermission: 'trips:write' as const,
        };
      case 'delivered':
        return {
          targetStatus: 'return_closed' as const,
          label: 'Close Return',
          requiresPermission: 'trips:write' as const,
        };
      case 'return_closed':
        return {
          targetStatus: 'verified' as const,
          label: 'Verify Trip',
          requiresPermission: 'trips:verify' as const,
        };
      case 'verified':
        return {
          targetStatus: 'financially_closed' as const,
          label: 'Financially Close',
          requiresPermission: 'trips:verify' as const,
        };
      default:
        return null;
    }
  })();

  const actionDisabledReason = (() => {
    if (!nextAction) return null;
    if (nextAction.targetStatus === 'started' && trip?.start_odometer_km == null) {
      return 'Accepted start odometer required to start trip';
    }
    if (nextAction.targetStatus === 'return_closed' && trip?.end_odometer_km == null) {
      return 'Accepted end odometer required to close return';
    }
    if (nextAction.targetStatus === 'financially_closed' && !canFinanciallyClose) {
      return financialCloseBlockers[0] || 'Outstanding financial requirements';
    }
    return null;
  })();

  function openReadingModal(type: 'start_odometer' | 'end_odometer', override = false) {
    setReadingType(type);
    setIsOverrideMode(override);
    let defaultVal = '';
    if (type === 'start_odometer') {
      if (trip?.start_odometer_km != null) {
        defaultVal = String(trip.start_odometer_km);
      } else if (vehicle?.current_odometer_km != null) {
        defaultVal = String(vehicle.current_odometer_km);
      }
    } else {
      if (trip?.end_odometer_km != null) {
        defaultVal = String(trip.end_odometer_km);
      } else if (trip?.start_odometer_km != null) {
        defaultVal = String(trip.start_odometer_km);
      }
    }
    setReadingValue(defaultVal);
    setOverrideReason('');
    setReadingDirty(false);
    setReadingError(null);
    setShowReadingModal(true);
  }

  async function handleAdvanceStatus() {
    if (!trip || !nextAction) return;

    if (actionDisabledReason) {
      toast({
        type: 'warning',
        title: 'Action requirement missing',
        description: actionDisabledReason,
      });
      return;
    }

    setBusy(true);
    setFinancialCloseError(null);
    try {
      const updated = await opsApi.trips.transitionStatus(trip.id, {
        to_status: nextAction.targetStatus,
      });
      setTrip(updated);
      toast({
        type: 'success',
        title: 'Trip advanced',
        description: `Trip is now ${updated.status.replace(/_/g, ' ')}.`,
      });
      await load();
    } catch (err) {
      const msg = getErrorMessage(err);
      if (nextAction.targetStatus === 'financially_closed') {
        setFinancialCloseError(msg);
      }
      toast({
        type: 'error',
        title: 'Status transition failed',
        description: msg,
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveReading() {
    if (!trip) return;
    const val = parseFloat(readingValue);
    if (isNaN(val) || val < 0) {
      setReadingError('Please enter a valid positive odometer reading.');
      return;
    }
    if (readingType === 'end_odometer' && trip.start_odometer_km != null) {
      const startOdo = Number(trip.start_odometer_km);
      if (val < startOdo) {
        setReadingError(
          `End odometer reading (${val.toLocaleString()} km) must be greater than or equal to start odometer (${startOdo.toLocaleString()} km).`
        );
        return;
      }
    }
    if (isOverrideMode && !overrideReason.trim()) {
      setReadingError('A mandatory reason is required for manual odometer overrides.');
      return;
    }

    setBusy(true);
    setReadingError(null);
    try {
      await opsApi.trips.recordReading(trip.id, {
        reading_type: readingType,
        value: val,
        override_reason: isOverrideMode ? overrideReason.trim() : null,
      });

      toast({
        type: 'success',
        title: 'Reading recorded',
        description: `${readingType === 'start_odometer' ? 'Start' : 'End'} odometer saved (${val.toLocaleString()} km).`,
      });

      setShowReadingModal(false);
      setReadingDirty(false);
      await load();
    } catch (err) {
      setReadingError(getErrorMessage(err, 'Failed to record reading.'));
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="p-10 text-center text-sm text-slate-400">Loading trip sheet…</div>;
  }

  if (isForbidden) {
    return (
      <div className="max-w-6xl mx-auto pb-12 space-y-6">
        <PageHeader
          title="Trip Sheet"
          breadcrumbs={[{ label: 'Operations' }, { label: 'Trips', to: '/app/trips' }, { label: 'Access Denied' }]}
        />
        <div className="p-10">
          <EmptyState
            title="You don't have access to this area"
            description="You do not have permission to view this trip sheet. Ask an administrator to grant the required permission."
          />
        </div>
      </div>
    );
  }

  if (error || !trip) {
    return (
      <div>
        <PageHeader
          title="Trip Not Found"
          breadcrumbs={[{ label: 'Operations' }, { label: 'Trips', to: '/app/trips' }]}
        />
        <Card className="p-6 text-center text-rose-700">{error || 'Trip not found.'}</Card>
      </div>
    );
  }

  const hasStartOdo = trip.start_odometer_km != null;
  const hasEndOdo = trip.end_odometer_km != null;

  return (
    <div className="max-w-6xl mx-auto pb-12 space-y-6">
      <PageHeader
        title={trip.trip_no}
        breadcrumbs={[
          { label: 'Operations' },
          { label: 'Trips', to: '/app/trips' },
          { label: trip.trip_no },
        ]}
        description={`Job ${trip.job_no} • Vehicle ${vehicle?.unit_no || trip.vehicle_unit_no}${vehicle?.registration_no ? ` (${vehicle.registration_no})` : ''} • Driver ${driver?.full_name || trip.driver_name || 'Unassigned'}`}
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" icon={Printer} onClick={() => window.print()}>
              Print Trip Sheet
            </Button>
            <Button
              variant="outline"
              size="sm"
              icon={Compass}
              onClick={() => setShowReplayModal(true)}
            >
              GPS Replay
            </Button>

            {nextAction && can(nextAction.requiresPermission) && (
              <div className="flex flex-col items-end gap-1">
                {nextAction.targetStatus === 'financially_closed' && (
                  (job && job.status !== 'invoiced') ? (
                    <span className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded">
                      Linked job {trip.job_no} is not invoiced ({job.status})
                    </span>
                  ) : financialCloseError ? (
                    <span className="text-[11px] text-rose-700 bg-rose-50 border border-rose-200 px-2 py-0.5 rounded max-w-sm text-right">
                      {financialCloseError}
                    </span>
                  ) : null
                )}
                {actionDisabledReason && (
                  <span className="text-[11px] text-amber-600 font-medium">
                    {actionDisabledReason}
                  </span>
                )}
                <Button
                  variant="primary"
                  size="sm"
                  icon={ArrowRight}
                  disabled={busy || Boolean(actionDisabledReason)}
                  onClick={handleAdvanceStatus}
                  title={actionDisabledReason || undefined}
                >
                  {nextAction.label}
                </Button>
              </div>
            )}
          </div>
        }
      />

      {/* Trip Stepper Card */}
      <Card className="p-5">
        <div className="mb-4 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Trip Progression
          </span>
          <StatusBadge status={trip.status} />
        </div>

        <div className="grid grid-cols-4 sm:grid-cols-8 gap-2 text-center text-xs">
          {TRIP_PROGRESS_STEPS.map((step, idx) => {
            const currentIdx = TRIP_PROGRESS_STEPS.findIndex((s) => s.key === trip.status);
            const isDone = currentIdx > idx || trip.status === 'financially_closed';
            const isCurrent = trip.status === step.key;

            return (
              <div key={step.key} className="flex flex-col items-center">
                <div
                  className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-semibold transition-colors ${
                    isCurrent
                      ? 'bg-brand-800 text-white shadow-sm ring-4 ring-brand-100'
                      : isDone
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-100 text-slate-400'
                  }`}
                >
                  {isDone ? '✓' : idx + 1}
                </div>
                <span
                  className={`mt-1.5 text-[11px] leading-tight font-medium ${
                    isCurrent
                      ? 'text-brand-950 font-bold'
                      : isDone
                      ? 'text-slate-700'
                      : 'text-slate-400'
                  }`}
                >
                  {step.label}
                </span>
              </div>
            );
          })}
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Column (8 cols): Journey Details, Odometer Readings */}
        <div className="lg:col-span-8 space-y-6">
          {/* Odometer & Readings Section */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
              <div>
                <h2 className="font-display text-base font-semibold text-brand-950">
                  Odometer & Mileage Readings
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Required start/end odometer readings directly control trip progression.
                </p>
              </div>
            </div>

            <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              {/* Start Odometer */}
              <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span className="font-medium flex items-center gap-1.5">
                    <Gauge size={14} className="text-brand-700" /> Start Odometer
                  </span>
                  {hasStartOdo && (can('trips:override') || (can('trips:write') && ['draft', 'planned', 'dispatched'].includes(trip.status))) && (
                    <button
                      onClick={() => openReadingModal('start_odometer', true)}
                      className="text-[11px] text-brand-700 hover:underline font-semibold"
                    >
                      {['draft', 'planned', 'dispatched'].includes(trip.status) ? 'Correct' : 'Override'}
                    </button>
                  )}
                </div>

                <p className="mt-2 text-xl font-bold font-mono text-brand-950">
                  {hasStartOdo ? `${Number(trip.start_odometer_km).toLocaleString()} km` : 'Not recorded'}
                </p>

                {!hasStartOdo && can('trips:write') && (
                  <Button
                    variant="outline"
                    size="xs"
                    icon={Plus}
                    className="mt-3 w-full"
                    onClick={() => openReadingModal('start_odometer')}
                  >
                    Record Start Odometer
                  </Button>
                )}
              </div>

              {/* End Odometer */}
              <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span className="font-medium flex items-center gap-1.5">
                    <Gauge size={14} className="text-emerald-700" /> End Odometer
                  </span>
                  {hasEndOdo && can('trips:override') && (
                    <button
                      onClick={() => openReadingModal('end_odometer', true)}
                      className="text-[11px] text-brand-700 hover:underline font-semibold"
                    >
                      Override
                    </button>
                  )}
                </div>

                <p className="mt-2 text-xl font-bold font-mono text-brand-950">
                  {hasEndOdo ? `${Number(trip.end_odometer_km).toLocaleString()} km` : 'Pending return'}
                </p>

                {!hasEndOdo && can('trips:write') && (
                  <Button
                    variant="outline"
                    size="xs"
                    icon={Plus}
                    className="mt-3 w-full"
                    onClick={() => openReadingModal('end_odometer')}
                  >
                    Record End Odometer
                  </Button>
                )}
              </div>

              {/* Total Distance */}
              <div className="rounded-xl border border-slate-200 bg-brand-50/40 p-4">
                <div className="text-xs text-slate-500 font-medium flex items-center gap-1.5">
                  <RouteIcon size={14} className="text-brand-800" /> Trip Distance
                </div>

                <p className="mt-2 text-xl font-bold font-mono text-brand-900">
                  {trip.distance_km != null ? `${Number(trip.distance_km).toLocaleString()} km` : 'Calculating…'}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">
                  {hasStartOdo && hasEndOdo ? 'Verified by odometer difference' : 'Requires both odometer readings'}
                </p>
              </div>
            </CardBody>
          </Card>

          {/* Journey Timing & Milestones */}
          <Card>
            <CardHeader title="Journey Milestones" />
            <CardBody className="grid grid-cols-2 gap-4 sm:grid-cols-4 text-xs">
              <div>
                <span className="text-slate-400 block font-medium">Started At</span>
                <span className="mt-1 font-semibold text-slate-800 block">
                  {trip.start_at ? formatDateTime(trip.start_at) : '—'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Arrived At</span>
                <span className="mt-1 font-semibold text-slate-800 block">
                  {trip.arrived_at ? formatDateTime(trip.arrived_at) : '—'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Delivered At</span>
                <span className="mt-1 font-semibold text-slate-800 block">
                  {trip.delivered_at ? formatDateTime(trip.delivered_at) : '—'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Return Closed At</span>
                <span className="mt-1 font-semibold text-slate-800 block">
                  {trip.end_at ? formatDateTime(trip.end_at) : '—'}
                </span>
              </div>
            </CardBody>
          </Card>

          {/* Costs Section (Fuel, Expenses, Advances & Incentives) */}
          <Card>
            <CardHeader
              title={`Trip Costs • Total: ${formatCurrency(totalTripCost)}`}
              subtitle="Fuel consumption logs, operational expenses, advances, and incentives on this trip."
              action={
                <div className="flex flex-wrap items-center gap-2">
                  {(can('fuel:write') || can('fuel:create')) && (
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={Fuel}
                      onClick={() => setShowFuelModal(true)}
                    >
                      Add Fuel
                    </Button>
                  )}
                  {can('expenses:write') && (
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={Receipt}
                      onClick={() => {
                        setEditingExpense(null);
                        setShowExpenseModal(true);
                      }}
                    >
                      Add Expense
                    </Button>
                  )}
                  {(can('advances:write') || can('advances:issue')) && (
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={Coins}
                      onClick={() => setShowAdvanceModal(true)}
                    >
                      Issue Advance
                    </Button>
                  )}
                  {can('incentives:write') && (
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={Award}
                      onClick={() => {
                        setEditingIncentive(null);
                        setShowIncentiveModal(true);
                      }}
                    >
                      Add Incentive
                    </Button>
                  )}
                </div>
              }
            />

            {/* KPI Summary Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-slate-100 border-b border-slate-100 bg-slate-50/50">
              <div className="p-3.5">
                <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
                  Fuel Quantity & Cost
                </span>
                <span className="mt-1 text-sm font-bold text-slate-800 font-mono block">
                  {totalLitres.toFixed(1)} L • {formatCurrency(totalFuelCost)}
                </span>
                <span className="text-xs text-slate-400">
                  {fuelRecords.length} fill-up{fuelRecords.length === 1 ? '' : 's'} logged
                </span>
              </div>
              <div className="p-3.5">
                <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
                  Trip Expenses
                </span>
                <span className="mt-1 text-sm font-bold text-brand-950 font-mono block">
                  {formatCurrency(totalExpenseCost)}
                </span>
                <span className="text-xs text-slate-400">
                  {expenseRecords.length} expense record{expenseRecords.length === 1 ? '' : 's'}
                </span>
              </div>
              <div className="p-3.5">
                <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
                  Driver Advances
                </span>
                <span className="mt-1 text-sm font-bold text-brand-950 font-mono block">
                  {formatCurrency(totalAdvancesCost)}
                </span>
                <span className="text-xs text-slate-400">
                  {advanceRecords.length} advance{advanceRecords.length === 1 ? '' : 's'} •{' '}
                  <strong className={openAdvances.length > 0 ? 'text-amber-600' : 'text-emerald-600'}>
                    {openAdvances.length} open
                  </strong>
                </span>
              </div>
              <div className="p-3.5">
                <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider block">
                  Driver Incentives
                </span>
                <span className="mt-1 text-sm font-bold text-brand-950 font-mono block">
                  {formatCurrency(totalIncentivesCost)}
                </span>
                <span className="text-xs text-slate-400">
                  {incentiveRecords.length} incentive{incentiveRecords.length === 1 ? '' : 's'} logged
                </span>
              </div>
            </div>

            <CardBody className="p-0">
              {/* Fuel Transactions Sub-Table */}
              <div className="p-4 border-b border-slate-100 bg-white">
                <div className="flex items-center justify-between mb-2.5">
                  <div className="flex items-center gap-2">
                    <Fuel size={14} className="text-amber-600" />
                    <span className="text-xs font-semibold text-slate-800 uppercase tracking-wide">
                      Fuel Logs ({fuelRecords.length})
                    </span>
                  </div>
                </div>

                {fuelRecords.length === 0 ? (
                  <p className="text-xs text-slate-400 py-2">No fuel transactions logged for this trip.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-100 text-[11px] text-slate-400">
                          <th className="pb-2 font-medium">Fuel No</th>
                          <th className="pb-2 font-medium">Date & Time</th>
                          <th className="pb-2 font-medium text-right">Litres</th>
                          <th className="pb-2 font-medium text-right">Rate</th>
                          <th className="pb-2 font-medium text-right">Total</th>
                          <th className="pb-2 font-medium text-center">Status</th>
                          <th className="pb-2 font-medium">Anomalies</th>
                          <th className="pb-2 font-medium text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-50">
                        {fuelRecords.map((f) => {
                          const fExceptions = exceptions.filter((ex) => ex.source_entity_id === f.id);
                          const fFlags = Array.isArray(f.control_flags) ? f.control_flags : [];
                          const visibleFuelExceptions = fExceptions.filter(
                            (ex) => !isExceptionCoveredByControlFlags(ex.exception_type, fFlags)
                          );
                          const isDraft = f.status === 'draft';
                          const isBusy = costActionBusyId === f.id;
                          return (
                            <tr key={f.id} className="hover:bg-slate-50/60">
                              <td className="py-2.5 font-mono font-semibold text-brand-950 whitespace-nowrap">{f.fuel_no}</td>
                              <td className="py-2.5 text-slate-600 whitespace-nowrap">{formatDateTime(f.transacted_at)}</td>
                              <td className="py-2.5 text-right font-mono text-slate-800 whitespace-nowrap tabular-nums">{Number(f.litres).toFixed(2)} L</td>
                              <td className="py-2.5 text-right font-mono text-slate-500 whitespace-nowrap tabular-nums">{Number(f.rate_per_litre).toFixed(3)}</td>
                              <td className="py-2.5 text-right font-mono font-bold text-slate-900 whitespace-nowrap tabular-nums">{formatCurrency(f.total_cost)}</td>
                              <td className="py-2.5 text-center"><StatusBadge status={f.status} /></td>
                              <td className="py-2.5">
                                {visibleFuelExceptions.length === 0 ? (
                                  <span className="text-slate-300">—</span>
                                ) : (
                                  <div className="flex flex-wrap gap-1">
                                    {visibleFuelExceptions.map((ex) => {
                                      const badge = getExceptionBadgeProps(ex.exception_type);
                                      return (
                                        <Badge key={ex.id} tone={badge.tone} className="text-[10px]" title={badge.description}>
                                          <AlertTriangle size={10} className="mr-0.5 inline" />
                                          {badge.label}
                                        </Badge>
                                      );
                                    })}
                                  </div>
                                )}
                              </td>
                              <td className="py-2.5 text-right">
                                {isDraft && can('fuel:write') && (
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    disabled={isBusy}
                                    onClick={() => handleSubmitFuel(f.id, f.fuel_no)}
                                    title="Submit Fuel"
                                  >
                                    <Send size={11} className="mr-1" />
                                    Submit
                                  </Button>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Operational Expenses Sub-Table */}
              <div className="p-4 border-b border-slate-100 bg-white">
                <div className="flex items-center justify-between mb-2.5">
                  <div className="flex items-center gap-2">
                    <Receipt size={14} className="text-emerald-600" />
                    <span className="text-xs font-semibold text-slate-800 uppercase tracking-wide">
                      Trip Expenses ({expenseRecords.length})
                    </span>
                  </div>
                </div>

                {expenseRecords.length === 0 ? (
                  <p className="text-xs text-slate-400 py-2">No operational expenses logged for this trip.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-100 text-[11px] text-slate-400">
                          <th className="pb-2 font-medium">Expense No</th>
                          <th className="pb-2 font-medium">Date</th>
                          <th className="pb-2 font-medium">Category</th>
                          <th className="pb-2 font-medium">Receipt No</th>
                          <th className="pb-2 font-medium text-right">Amount</th>
                          <th className="pb-2 font-medium text-center">Status</th>
                          <th className="pb-2 font-medium">Control Flags</th>
                          <th className="pb-2 font-medium text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-50">
                        {expenseRecords.map((e) => {
                          const eExceptions = exceptions.filter((ex) => ex.source_entity_id === e.id);
                          const eFlags = Array.isArray(e.control_flags) ? e.control_flags : [];
                          const visibleExpenseExceptions = eExceptions.filter(
                            (ex) => !isExceptionCoveredByControlFlags(ex.exception_type, eFlags)
                          );
                          const isDraft = e.status === 'draft';
                          const isBusy = costActionBusyId === e.id;

                          // Check if expense date is outside the actual or planned trip window (#46)
                          const startWindow = trip?.start_at || trip?.planned_departure_at || trip?.scheduled_pickup_at;
                          const endWindow = trip?.end_at || trip?.planned_delivery_at || trip?.scheduled_delivery_at;
                          const expenseDay = e.expense_date ? e.expense_date.slice(0, 10) : '';
                          let isDateOutside = Boolean(
                            e.is_date_outside_trip_window ||
                            (Array.isArray(e.control_flags) && e.control_flags.includes('date_outside_trip_window'))
                          );
                          if (!isDateOutside) {
                            if (expenseDay && startWindow && expenseDay < startWindow.slice(0, 10)) isDateOutside = true;
                            if (expenseDay && endWindow && expenseDay > endWindow.slice(0, 10)) isDateOutside = true;
                          }

                          return (
                            <tr key={e.id} className="hover:bg-slate-50/60">
                              <td className="py-2.5 font-mono font-semibold text-brand-950 whitespace-nowrap">{e.expense_no}</td>
                              <td className="py-2.5 text-slate-600 whitespace-nowrap">{formatDate(e.expense_date, 'short')}</td>
                              <td className="py-2.5 font-medium text-slate-800">{categoryMap.get(e.expense_category) || 'Expense'}</td>
                              <td className="py-2.5 text-slate-500 font-mono whitespace-nowrap">{e.receipt_no || '—'}</td>
                              <td className="py-2.5 text-right font-mono font-bold text-slate-900 whitespace-nowrap tabular-nums">{formatCurrency(e.amount)}</td>
                              <td className="py-2.5 text-center"><StatusBadge status={e.status} /></td>
                              <td className="py-2.5">
                                {visibleExpenseExceptions.length === 0 && !isDateOutside ? (
                                  <span className="text-slate-300">—</span>
                                ) : (
                                  <div className="flex flex-wrap gap-1">
                                    {isDateOutside && (
                                      <Badge tone="warning" className="text-[10px]" title="Expense date is outside the departure and delivery window">
                                        <AlertTriangle size={10} className="mr-0.5 inline" />
                                        Date outside trip window
                                      </Badge>
                                    )}
                                    {visibleExpenseExceptions.map((ex) => {
                                      const badge = getExceptionBadgeProps(ex.exception_type);
                                      return (
                                        <Badge key={ex.id} tone={badge.tone} className="text-[10px]" title={badge.description}>
                                          <AlertTriangle size={10} className="mr-0.5 inline" />
                                          {badge.label}
                                        </Badge>
                                      );
                                    })}
                                  </div>
                                )}
                              </td>
                              <td className="py-2.5 text-right">
                                {isDraft && can('expenses:write') && (
                                  <div className="flex items-center justify-end gap-1">
                                    <Button
                                      variant="secondary"
                                      size="xs"
                                      disabled={isBusy}
                                      onClick={() => {
                                        setEditingExpense(e);
                                        setShowExpenseModal(true);
                                      }}
                                      title="Edit Expense"
                                    >
                                      <Edit2 size={11} className="mr-1" />
                                      Edit
                                    </Button>
                                    <Button
                                      variant="secondary"
                                      size="xs"
                                      disabled={isBusy}
                                      onClick={() => handleSubmitExpense(e.id, e.expense_no)}
                                      title="Submit Expense"
                                    >
                                      <Send size={11} className="mr-1" />
                                      Submit
                                    </Button>
                                    <Button
                                      variant="secondary"
                                      size="xs"
                                      disabled={isBusy}
                                      onClick={() => handleDeleteExpense(e.id, e.expense_no)}
                                      title="Delete Expense"
                                      className="text-rose-600 hover:text-rose-700 hover:bg-rose-50"
                                    >
                                      <Trash2 size={11} className="mr-1" />
                                      Delete
                                    </Button>
                                  </div>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Driver Advances Sub-Table */}
              <div className="p-4 border-b border-slate-100 bg-white">
                <div className="flex items-center justify-between mb-2.5">
                  <div className="flex items-center gap-2">
                    <Coins size={14} className="text-brand-600" />
                    <span className="text-xs font-semibold text-slate-800 uppercase tracking-wide">
                      Driver Advances ({advanceRecords.length})
                    </span>
                  </div>
                </div>

                {advanceRecords.length === 0 ? (
                  <p className="text-xs text-slate-400 py-2">No advances issued for this trip.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-100 text-[11px] text-slate-400">
                          <th className="pb-2 font-medium">Advance No</th>
                          <th className="pb-2 font-medium">Issued At</th>
                          <th className="pb-2 font-medium text-right">Amount</th>
                          <th className="pb-2 font-medium text-right">Settled Amount</th>
                          <th className="pb-2 font-medium text-right">Balance</th>
                          <th className="pb-2 font-medium text-center">Status</th>
                          <th className="pb-2 font-medium text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-50">
                        {advanceRecords.map((a) => {
                          const isBusy = costActionBusyId === a.id;
                          const isOpen = a.status === 'open';
                          const bal = a.balance ?? a.remaining_balance ?? (parseFloat(a.amount) - parseFloat(a.settled_amount || '0'));
                          return (
                            <tr key={a.id} className="hover:bg-slate-50/60">
                              <td className="py-2.5 font-mono font-semibold text-brand-950">{a.advance_no}</td>
                              <td className="py-2.5 text-slate-600">{formatDateTime(a.issued_at)}</td>
                              <td className="py-2.5 text-right font-mono font-bold text-slate-900">{formatCurrency(a.amount)}</td>
                              <td className="py-2.5 text-right font-mono text-slate-700">{formatCurrency(a.settled_amount)}</td>
                              <td className="py-2.5 text-right font-mono font-semibold text-amber-700">{formatCurrency(bal)}</td>
                              <td className="py-2.5 text-center"><StatusBadge status={a.status} /></td>
                              <td className="py-2.5 text-right">
                                {isOpen && can('expenses:reconcile') && (
                                  <Button
                                    variant="secondary"
                                    size="sm"
                                    disabled={isBusy}
                                    onClick={() => handleSettleAdvance(a.id, a.advance_no)}
                                    title="Settle Advance"
                                  >
                                    Settle
                                  </Button>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Driver Incentives Sub-Table */}
              <div className="p-4 bg-white">
                <div className="flex items-center justify-between mb-2.5">
                  <div className="flex items-center gap-2">
                    <Award size={14} className="text-amber-500" />
                    <span className="text-xs font-semibold text-slate-800 uppercase tracking-wide">
                      Driver Incentives ({incentiveRecords.length})
                    </span>
                  </div>
                </div>

                {incentiveRecords.length === 0 ? (
                  <p className="text-xs text-slate-400 py-2">No incentives logged for this trip.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-100 text-[11px] text-slate-400">
                          <th className="pb-2 font-medium">Incentive Type</th>
                          <th className="pb-2 font-medium">Date</th>
                          <th className="pb-2 font-medium text-right">Amount</th>
                          <th className="pb-2 font-medium text-center">Status</th>
                          <th className="pb-2 font-medium text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-50">
                        {incentiveRecords.map((i) => {
                          const isBusy = costActionBusyId === i.id;
                          const isDraft = i.status === 'draft';
                          return (
                            <tr key={i.id} className="hover:bg-slate-50/60">
                              <td className="py-2.5 font-medium text-slate-900 capitalize">
                                {i.incentive_type.replace(/_/g, ' ')}
                              </td>
                              <td className="py-2.5 text-slate-600">{formatDate(i.incentive_date, 'short')}</td>
                              <td className="py-2.5 text-right font-mono font-bold text-slate-900">{formatCurrency(i.amount)}</td>
                              <td className="py-2.5 text-center"><StatusBadge status={i.status} /></td>
                              <td className="py-2.5 text-right">
                                {isDraft && can('incentives:write') && (
                                  <div className="flex items-center justify-end gap-1.5">
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      icon={Edit2}
                                      onClick={() => {
                                        setEditingIncentive(i);
                                        setShowIncentiveModal(true);
                                      }}
                                    >
                                      Edit
                                    </Button>
                                    <Button
                                      variant="secondary"
                                      size="sm"
                                      disabled={isBusy}
                                      onClick={() => handleSubmitIncentive(i.id)}
                                      title="Submit Incentive"
                                    >
                                      <Send size={11} className="mr-1" />
                                      Submit
                                    </Button>
                                  </div>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </CardBody>
          </Card>

          {/* Events Timeline */}
          <Card>
            <CardHeader
              title={`Events Timeline (${events.length})`}
              subtitle="Audited status transitions, operational notes, and geofence updates."
            />
            <CardBody className="p-0">
              <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
                {events.map((ev) => (
                  <div key={ev.id} className="flex items-start gap-3 px-6 py-3 text-xs">
                    <div className="h-6 w-6 rounded-full bg-brand-50 text-brand-700 flex items-center justify-center shrink-0 mt-0.5">
                      <Clock size={13} />
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-800 capitalize">
                          {ev.event_type.replace(/_/g, ' ')}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {formatDateTime(ev.occurred_at)}
                        </span>
                      </div>
                      <p className="text-slate-600 mt-0.5">
                        {ev.from_status && ev.to_status ? (
                          <>
                            Transitioned from <span className="font-medium">{ev.from_status}</span> to{' '}
                            <span className="font-medium">{ev.to_status}</span>
                          </>
                        ) : (
                          'Recorded trip event'
                        )}
                      </p>
                    </div>
                  </div>
                ))}

                {events.length === 0 && (
                  <div className="p-8 text-center text-xs text-slate-400">
                    No status events logged yet.
                  </div>
                )}
              </div>
            </CardBody>
          </Card>
        </div>

        {/* Right Column (4 cols): Resource Info, Verification, Exceptions */}
        <div className="lg:col-span-4 space-y-6">
          {/* Resource Details */}
          <Card>
            <CardHeader title="Allocated Resources" />
            <CardBody className="space-y-3.5 text-xs">
              <div className="flex items-center gap-3 rounded-lg border border-slate-200 p-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-700 shrink-0">
                  <Truck size={17} />
                </div>
                <div className="min-w-0">
                  <p className="font-semibold text-slate-900">
                    {vehicle?.unit_no || trip.vehicle_unit_no}
                    {vehicle?.registration_no ? ` (${vehicle.registration_no})` : ''}
                  </p>
                  <p className="text-[11px] text-slate-400">Prime Mover</p>
                </div>
              </div>

              {trip.trailer && (
                <div className="flex items-center gap-3 rounded-lg border border-slate-200 p-3">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700 shrink-0">
                    <Truck size={17} />
                  </div>
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900">
                      {trailer?.unit_no || 'Trailer'}
                      {trailer?.registration_no ? ` (${trailer.registration_no})` : ''}
                    </p>
                    <p className="text-[11px] text-slate-400">Trailer Attached</p>
                  </div>
                </div>
              )}

              <div className="flex items-center gap-3 rounded-lg border border-slate-200 p-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-50 text-sky-700 shrink-0">
                  <UserRound size={17} />
                </div>
                <div className="min-w-0">
                  <p className="font-semibold text-slate-900">
                    {driver?.full_name || trip.driver_name || 'No driver assigned'}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    Assigned Driver{(driver as any)?.license_no ? ` • Lic: ${(driver as any).license_no}` : ''}
                  </p>
                </div>
              </div>
            </CardBody>
          </Card>

          {/* Verification Status Card */}
          <Card className="p-4 space-y-3 text-xs">
            <div className="flex items-center gap-2 text-brand-900 font-semibold">
              <ShieldCheck size={18} className="text-brand-700" />
              <span>Trip Verification & Closure</span>
            </div>

            <div className="space-y-2 border-t border-slate-100 pt-2 text-slate-600">
              <div className="flex justify-between">
                <span>Verified At:</span>
                <span className="font-medium text-slate-800">
                  {trip.verified_at ? formatDateTime(trip.verified_at) : 'Pending'}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Financially Closed:</span>
                <span className="font-medium text-slate-800">
                  {trip.financially_closed_at ? formatDateTime(trip.financially_closed_at) : 'Pending'}
                </span>
              </div>
            </div>

            {nextAction?.targetStatus === 'financially_closed' && (
              <div className="mt-3 pt-3 border-t border-slate-100 space-y-2.5">
                <p className="font-semibold text-slate-800">Financial Closure Prerequisites:</p>
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 space-y-2 text-[11px]">
                  {/* Guard 1: Linked Job Status */}
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-700">
                      {isJobInvoiced ? (
                        <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle size={13} className="text-rose-500 shrink-0" />
                      )}
                      Linked Job Invoiced
                    </span>
                    <span className="flex items-center gap-1.5">
                      <span
                        className={`font-semibold capitalize ${
                          isJobInvoiced ? 'text-emerald-700' : 'text-rose-600'
                        }`}
                      >
                        {job ? job.status : 'Loading…'}
                      </span>
                      {!isJobInvoiced && (
                        <Link
                          to="/app/finance/billing"
                          className="text-[10px] text-brand-700 underline font-normal"
                          title="Open Billing Work Queue"
                        >
                          Bill in Queue →
                        </Link>
                      )}
                    </span>
                  </div>

                  {/* Guard 2: Fuel Transactions */}
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-700">
                      {outstandingFuel.length === 0 ? (
                        <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle size={13} className="text-amber-500 shrink-0" />
                      )}
                      Fuel Approved
                    </span>
                    <span
                      className={`font-medium ${
                        outstandingFuel.length === 0 ? 'text-emerald-700' : 'text-amber-600'
                      }`}
                    >
                      {outstandingFuel.length === 0
                        ? `All Clear (${fuelRecords.length})`
                        : `${outstandingFuel.length} Draft/Submitted`}
                    </span>
                  </div>

                  {/* Guard 3: Trip Expenses */}
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-700">
                      {outstandingExpenses.length === 0 ? (
                        <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle size={13} className="text-amber-500 shrink-0" />
                      )}
                      Expenses Approved
                    </span>
                    <span
                      className={`font-medium ${
                        outstandingExpenses.length === 0 ? 'text-emerald-700' : 'text-amber-600'
                      }`}
                    >
                      {outstandingExpenses.length === 0
                        ? `All Clear (${expenseRecords.length})`
                        : `${outstandingExpenses.length} Draft/Submitted`}
                    </span>
                  </div>

                  {/* Guard 4: Driver Incentives */}
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-700">
                      {outstandingIncentives.length === 0 ? (
                        <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle size={13} className="text-amber-500 shrink-0" />
                      )}
                      Incentives Approved
                    </span>
                    <span
                      className={`font-medium ${
                        outstandingIncentives.length === 0 ? 'text-emerald-700' : 'text-amber-600'
                      }`}
                    >
                      {outstandingIncentives.length === 0
                        ? `All Clear (${incentiveRecords.length})`
                        : `${outstandingIncentives.length} Draft/Submitted`}
                    </span>
                  </div>

                  {/* Guard 5: Driver Advances */}
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-slate-700">
                      {openAdvances.length === 0 ? (
                        <CheckCircle2 size={13} className="text-emerald-600 shrink-0" />
                      ) : (
                        <XCircle size={13} className="text-rose-500 shrink-0" />
                      )}
                      Advances Settled
                    </span>
                    <span
                      className={`font-medium ${
                        openAdvances.length === 0 ? 'text-emerald-700' : 'text-rose-600'
                      }`}
                    >
                      {openAdvances.length === 0
                        ? `All Settled (${advanceRecords.length})`
                        : `${openAdvances.length} Open`}
                    </span>
                  </div>
                </div>

                {financialCloseBlockers.length > 0 && (
                  <div className="rounded-lg bg-amber-50 border border-amber-200 p-2 text-[11px] text-amber-800">
                    <p className="font-semibold">Closure Blocked:</p>
                    <ul className="list-disc pl-4 mt-0.5 space-y-0.5">
                      {financialCloseBlockers.map((b, idx) => (
                        <li key={idx}>{b}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {financialCloseError && (
                  <div className="rounded-lg bg-rose-50 border border-rose-200 p-2.5 text-xs text-rose-800">
                    <p className="font-semibold">Closure Refused:</p>
                    <p className="mt-0.5">{financialCloseError}</p>
                  </div>
                )}

                {can(nextAction.requiresPermission) && (
                  <Button
                    variant="primary"
                    size="sm"
                    className="w-full mt-2"
                    icon={ArrowRight}
                    disabled={busy || !canFinanciallyClose}
                    onClick={handleAdvanceStatus}
                  >
                    Financially Close Trip
                  </Button>
                )}
              </div>
            )}
          </Card>

          {/* Exceptions Card */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <div className="flex items-center gap-2">
                <AlertTriangle size={15} className="text-amber-600" />
                <span className="font-semibold text-xs text-brand-950">
                  Exceptions ({exceptions.length})
                </span>
              </div>
              <Link to="/app/exceptions" className="text-[11px] text-brand-700 hover:underline">
                View all
              </Link>
            </div>

            <CardBody className="p-0">
              <div className="divide-y divide-slate-100 text-xs">
                {exceptions.map((ex) => (
                  <div key={ex.id} className="p-3 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-800 uppercase text-[10.5px]">
                        {ex.exception_type.replace(/_/g, ' ')}
                      </span>
                      <StatusBadge status={ex.status} />
                    </div>
                    <p className="text-slate-500 text-[11px]">
                      Detected {formatDate(ex.detected_at, 'short')}
                    </p>
                    {ex.resolution_note && (
                      <p className="text-emerald-700 font-medium text-[11px]">
                        Resolution: {ex.resolution_note}
                      </p>
                    )}
                  </div>
                ))}

                {exceptions.length === 0 && (
                  <div className="p-6 text-center text-xs text-slate-400">
                    No exceptions logged for this trip.
                  </div>
                )}
              </div>
            </CardBody>
          </Card>
        </div>
      </div>

      {/* Record Odometer Modal */}
      <Modal
        open={showReadingModal}
        onClose={() => setShowReadingModal(false)}
        title={
          isOverrideMode
            ? `Override ${readingType === 'start_odometer' ? 'Start' : 'End'} Odometer`
            : `Record ${readingType === 'start_odometer' ? 'Start' : 'End'} Odometer`
        }
        subtitle={`Trip ${trip.trip_no} • Vehicle ${trip.vehicle_unit_no}`}
        dirty={readingDirty}
        footer={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowReadingModal(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={busy}
              onClick={handleSaveReading}
            >
              Save Reading
            </Button>
          </div>
        }
      >
        {readingError && (
          <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700 border border-rose-200">
            {readingError}
          </div>
        )}

        <div className="space-y-4 text-xs">
          <Field
            label={`${readingType === 'start_odometer' ? 'Start' : 'End'} Odometer (km)`}
            required
            hint={
              readingType === 'end_odometer' && trip.start_odometer_km != null
                ? `Must be greater than or equal to start odometer (${Number(trip.start_odometer_km).toLocaleString()} km).`
                : "Enter the vehicle's odometer reading in kilometres."
            }
          >
            <Input
              type="number"
              step="0.1"
              min={readingType === 'end_odometer' && trip.start_odometer_km != null ? String(trip.start_odometer_km) : '0'}
              placeholder="e.g. 104520.5"
              value={readingValue}
              onChange={(e) => {
                setReadingValue(e.target.value);
                setReadingDirty(true);
              }}
            />
          </Field>

          {isOverrideMode && (
            <Field
              label="Override Reason (Mandatory)"
              required
              hint="A mandatory audit reason is required when overriding an existing odometer reading."
            >
              <Textarea
                rows={3}
                placeholder="Explain why the previously recorded odometer reading is being modified..."
                value={overrideReason}
                onChange={(e) => {
                  setOverrideReason(e.target.value);
                  setReadingDirty(true);
                }}
              />
            </Field>
          )}
        </div>
      </Modal>

      {/* Fuel Entry Modal */}
      {trip && (
        <FuelModal
          open={showFuelModal}
          onClose={() => setShowFuelModal(false)}
          onSuccess={() => {
            load();
          }}
          prefill={{
            tripId: trip.id,
            vehicleId: trip.vehicle,
            driverId: trip.driver || undefined,
            branchId: trip.branch,
          }}
        />
      )}

      {/* Expense Entry Modal */}
      {trip && (
        <ExpenseModal
          open={showExpenseModal}
          onClose={() => {
            setShowExpenseModal(false);
            setEditingExpense(null);
          }}
          expenseToEdit={editingExpense}
          onSuccess={() => {
            setShowExpenseModal(false);
            setEditingExpense(null);
            load();
          }}
          prefill={{
            tripId: trip.id,
            jobId: trip.job || undefined,
            vehicleId: trip.vehicle,
            driverId: trip.driver || undefined,
            branchId: trip.branch,
          }}
        />
      )}

      {/* Driver Advance Modal */}
      {trip && (
        <DriverAdvanceModal
          open={showAdvanceModal}
          onClose={() => setShowAdvanceModal(false)}
          onSuccess={() => {
            setShowAdvanceModal(false);
            load();
          }}
          prefill={{
            driverId: trip.driver || undefined,
            tripId: trip.id,
          }}
        />
      )}

      {/* Driver Incentive Modal */}
      {trip && (
        <IncentiveModal
          open={showIncentiveModal}
          onClose={() => {
            setShowIncentiveModal(false);
            setEditingIncentive(null);
          }}
          onSuccess={() => {
            setShowIncentiveModal(false);
            setEditingIncentive(null);
            load();
          }}
          prefill={{
            driverId: trip.driver || undefined,
            tripId: trip.id,
          }}
          incentiveToEdit={editingIncentive}
        />
      )}

      {/* GPS Trip Replay Modal */}
      {trip && (
        <TripReplayModal
          tripId={trip.id}
          tripNo={trip.trip_no}
          isOpen={showReplayModal}
          onClose={() => setShowReplayModal(false)}
        />
      )}
    </div>
  );
}
