import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Filter,
  ExternalLink,
  Clock,
  ShieldAlert,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Field, Select, Textarea } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/lib/auth';
import { formatSourceModule } from '@/lib/exceptionUtils';
import {
  opsApi,
  extractResults,
  extractCount,
  type OperationException,
} from '@/lib/opsApi';
import { formatDateTime } from '@/lib/utils';

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Open', value: 'open' },
  { label: 'Resolved', value: 'resolved' },
];

const SOURCE_MODULE_OPTIONS = [
  { label: 'All Modules', value: '' },
  { label: 'Operations', value: 'operations' },
  { label: 'Tracking', value: 'tracking' },
  { label: 'Fuel', value: 'fuel' },
  { label: 'Expense', value: 'expense' },
  { label: 'Billing', value: 'billing' },
  { label: 'Maintenance', value: 'maintenance' },
];

const EXCEPTION_TYPE_OPTIONS = [
  { label: 'All Types', value: '' },
  { label: 'No Approval Rule', value: 'no_approval_rule' },
  { label: 'Delay', value: 'delay' },
  { label: 'Missing Information', value: 'missing_information' },
  { label: 'Missing Rate', value: 'missing_rate' },
  { label: 'KM Mismatch', value: 'km_mismatch' },
  { label: 'Stationary After Start', value: 'stationary_after_start' },
  { label: 'Route Deviation', value: 'route_deviation' },
  { label: 'Excessive Idling', value: 'excessive_idling' },
  { label: 'Tracker Offline', value: 'tracker_offline' },
  { label: 'Fuel Anomaly', value: 'fuel_anomaly' },
  { label: 'Fuel Duplicate', value: 'fuel_duplicate' },
  { label: 'Fuel Odometer Regression', value: 'fuel_odometer_regression' },
  { label: 'Fuel Efficiency Deviation', value: 'fuel_efficiency_deviation' },
  { label: 'Fuel Sensor Mismatch', value: 'fuel_sensor_mismatch' },
  { label: 'Fuel Drain', value: 'fuel_drain' },
  { label: 'Expense Above Limit', value: 'expense_above_limit' },
  { label: 'Expense Missing Receipt', value: 'expense_missing_receipt' },
  { label: 'Expense Duplicate Receipt', value: 'expense_duplicate_receipt' },
  { label: 'Expense Unusual Amount', value: 'expense_unusual_amount' },
  { label: 'Expense Unapproved Category', value: 'expense_unapproved_category' },
  { label: 'Expense Closed Trip', value: 'expense_closed_trip' },
  { label: 'Expense Unavailable Vehicle', value: 'expense_unavailable_vehicle' },
];

export function ExceptionsPage() {
  const { can } = useAuth();

  const [exceptions, setExceptions] = useState<OperationException[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('open');
  const [moduleFilter, setModuleFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Resolve modal state
  const [resolveModalOpen, setResolveModalOpen] = useState(false);
  const [targetException, setTargetException] = useState<OperationException | null>(null);
  const [resolutionNote, setResolutionNote] = useState('');
  const [resolving, setResolving] = useState(false);
  const [resolveError, setResolveError] = useState<string | null>(null);

  function loadExceptions(signal?: AbortSignal) {
    setLoading(true);
    opsApi.exceptions
      .list(
        {
          page,
          page_size: pageSize,
          status: statusFilter || undefined,
          source_module: moduleFilter || undefined,
          exception_type: typeFilter || undefined,
        },
        signal
      )
      .then((res) => {
        setExceptions(extractResults(res));
        setTotalCount(extractCount(res));
        setError(null);
      })
      .catch((err) => {
        if (err.name === 'AbortError') return;
        setError(err.message || 'Failed to load exceptions');
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    loadExceptions(ctrl.signal);
    return () => ctrl.abort();
  }, [page, statusFilter, moduleFilter, typeFilter]);

  const filteredExceptions = useMemo(() => {
    if (!search.trim()) return exceptions;
    const q = search.toLowerCase();
    return exceptions.filter(
      (e) =>
        e.exception_type?.toLowerCase().includes(q) ||
        e.source_module?.toLowerCase().includes(q) ||
        e.id?.toLowerCase().includes(q) ||
        e.resolution_note?.toLowerCase().includes(q) ||
        (e as any).vehicle_unit_no?.toLowerCase().includes(q)
    );
  }, [exceptions, search]);

  function handleOpenResolve(ex: OperationException) {
    setTargetException(ex);
    setResolutionNote('');
    setResolveError(null);
    setResolveModalOpen(true);
  }

  async function handleConfirmResolve() {
    if (!targetException) return;
    if (!resolutionNote.trim()) {
      setResolveError('A resolution note is required to resolve this exception.');
      return;
    }

    setResolving(true);
    setResolveError(null);

    try {
      await opsApi.exceptions.resolve(targetException.id, {
        resolution_note: resolutionNote.trim(),
      });
      setResolveModalOpen(false);
      loadExceptions();
    } catch (err: any) {
      setResolveError(err.details?.detail || err.message || 'Failed to resolve exception.');
    } finally {
      setResolving(false);
    }
  }

  const columns: Column<OperationException>[] = [
    {
      key: 'type',
      header: 'Exception Type',
      render: (ex) => (
        <div className="flex flex-col gap-0.5">
          <div className="flex items-center gap-1.5">
            <span className="font-semibold text-slate-900 capitalize">
              {ex.exception_type.replace(/_/g, ' ')}
            </span>
          </div>
          <span className="text-[11px] text-slate-400 font-mono">ID: {ex.id.slice(0, 8)}</span>
        </div>
      ),
    },
    {
      key: 'module',
      header: 'Source Module',
      render: (ex) => (
        <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
          {formatSourceModule(ex.source_module)}
        </span>
      ),
    },
    {
      key: 'entity',
      header: 'Related Entity',
      render: (ex) => (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {ex.trip && (
            <Link
              to={`/app/trips/${ex.trip}`}
              className="inline-flex items-center gap-1 rounded bg-brand-50 px-1.5 py-0.5 text-brand-700 hover:bg-brand-100"
            >
              <span>Trip: {(ex as any).trip_no || ex.trip.slice(0, 8)}</span>
              <ExternalLink size={11} />
            </Link>
          )}
          {ex.job && (
            <Link
              to={`/app/jobs`}
              className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 text-slate-700 hover:bg-slate-200"
            >
              <span>Job: {(ex as any).job_no || ex.job.slice(0, 8)}</span>
              <ExternalLink size={11} />
            </Link>
          )}
          {ex.vehicle && (
            <Link
              to={`/app/fleet/vehicles/${ex.vehicle}`}
              className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 text-slate-700 hover:bg-slate-200"
            >
              <span>Vehicle: {(ex as any).vehicle_unit_no || (ex as any).vehicle_plate || ex.vehicle.slice(0, 8)}</span>
              <ExternalLink size={11} />
            </Link>
          )}
          {ex.source_entity_type && ex.source_entity_id && (
            <Link
              to={
                ex.source_entity_type === 'rrr'
                  ? `/app/rrr/${ex.source_entity_id}`
                  : ex.source_entity_type === 'invoice'
                  ? `/app/finance/invoices/${ex.source_entity_id}`
                  : ['fuel', 'fuel_txn', 'fuel_transaction'].includes(ex.source_entity_type || '')
                  ? `/app/finance/fuel`
                  : ex.source_entity_type === 'expense'
                  ? `/app/finance/expenses`
                  : ['job_card', 'maintenance', 'maintenance_job'].includes(ex.source_entity_type || '')
                  ? `/app/maintenance`
                  : ['credit_note', 'debit_note', 'notes', 'note'].includes(ex.source_entity_type || '')
                  ? `/app/finance/billing`
                  : '#'
              }
              className="inline-flex items-center gap-1 rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-amber-800 text-[11px] font-medium hover:bg-amber-100"
            >
              <span className="capitalize">
                {(ex as any).source_entity_label || ex.source_entity_type.replace(/_/g, ' ')}: {(ex as any).source_entity_number || String(ex.source_entity_id).slice(0, 8)}
              </span>
              <ExternalLink size={11} />
            </Link>
          )}
          {!ex.trip && !ex.job && !ex.vehicle && !ex.source_entity_id && <span className="text-slate-400">—</span>}
        </div>
      ),
    },
    {
      key: 'detected_at',
      header: 'Detected',
      render: (ex) => (
        <div className="flex flex-col text-xs text-slate-500">
          <span>{formatDateTime(ex.detected_at)}</span>
          <span className="text-[11px] text-slate-400 capitalize">By: {ex.detected_by}</span>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (ex) => (
        <StatusBadge
          status={ex.status}
          tone={ex.status === 'resolved' ? 'success' : 'danger'}
        />
      ),
    },
    {
      key: 'resolution',
      header: 'Resolution Note',
      render: (ex) =>
        ex.resolution_note ? (
          <p className="max-w-xs truncate text-xs text-slate-600" title={ex.resolution_note}>
            {ex.resolution_note}
          </p>
        ) : (
          <span className="text-xs text-slate-400 italic">Unresolved</span>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (ex) => {
        if (ex.status !== 'open') return null;
        if (!can('exceptions:write')) return null;

        return (
          <Button
            size="sm"
            variant="secondary"
            className="h-7 px-2.5 text-xs text-emerald-700 bg-emerald-50 hover:bg-emerald-100 border-emerald-200"
            onClick={(e) => {
              e.stopPropagation();
              handleOpenResolve(ex);
            }}
          >
            <CheckCircle2 size={13} className="mr-1" />
            Resolve
          </Button>
        );
      },
    },
  ];

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      <PageHeader
        title="Exceptions & Violations"
        description="Monitor operational anomalies, tracking deviations, fuel regressions, and expense threshold breaches."
        breadcrumbs={[
          { label: 'Operations', to: '/app/rrr' },
          { label: 'Exceptions' },
        ]}
      />

      {/* KPI summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="p-4 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Active Filter Results</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{totalCount}</p>
          </div>
          <div className="p-3 bg-brand-50 rounded-xl text-brand-700">
            <ShieldAlert size={22} />
          </div>
        </Card>
        <Card className="p-4 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Current View Status</p>
            <p className="text-2xl font-bold text-amber-600 capitalize mt-1">
              {statusFilter || 'All'}
            </p>
          </div>
          <div className="p-3 bg-amber-50 rounded-xl text-amber-700">
            <Clock size={22} />
          </div>
        </Card>
        <Card className="p-4 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Source Scope</p>
            <p className="text-2xl font-bold text-slate-800 mt-1">
              {formatSourceModule(moduleFilter) || 'All Modules'}
            </p>
          </div>
          <div className="p-3 bg-slate-100 rounded-xl text-slate-700">
            <Filter size={22} />
          </div>
        </Card>
      </div>

      <Toolbar>
        <div className="flex flex-1 flex-wrap items-center gap-3">
          <SearchInput
            placeholder="Search exceptions..."
            value={search}
            onChange={setSearch}
            className="w-64"
          />
          <div className="w-36">
            <Select
              options={STATUS_OPTIONS}
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="w-40">
            <Select
              options={SOURCE_MODULE_OPTIONS}
              value={moduleFilter}
              onChange={(e) => {
                setModuleFilter(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="w-48">
            <Select
              options={EXCEPTION_TYPE_OPTIONS}
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
            />
          </div>
        </div>
        <Button variant="secondary" onClick={() => loadExceptions()} disabled={loading}>
          Refresh
        </Button>
      </Toolbar>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertTriangle size={16} className="shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <Card>
        <DataTable
          columns={columns}
          data={filteredExceptions}
          keyField={(e) => e.id}
          loading={loading}
          emptyTitle="No exceptions found matching criteria."
        />
        {totalCount > pageSize && (
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
            <span>
              Showing {filteredExceptions.length} of {totalCount} exceptions
            </span>
            <div className="flex gap-1">
              <Button
                variant="secondary"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={page * pageSize >= totalCount}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Resolve Exception Modal */}
      <Modal
        open={resolveModalOpen}
        onClose={() => setResolveModalOpen(false)}
        title="Resolve Exception"
        subtitle={
          targetException
            ? `${targetException.exception_type.replace(/_/g, ' ').toUpperCase()} • ${formatSourceModule(targetException.source_module || 'Operations')}`
            : undefined
        }
        dirty={Boolean(resolutionNote.trim())}
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              onClick={() => setResolveModalOpen(false)}
              disabled={resolving}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              className="bg-emerald-600 hover:bg-emerald-700 text-white"
              onClick={handleConfirmResolve}
              disabled={resolving}
            >
              {resolving ? 'Resolving...' : 'Confirm Resolution'}
            </Button>
          </div>
        }
      >
        <div className="space-y-4 py-2">
          {resolveError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 flex items-start gap-2">
              <AlertTriangle size={15} className="shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">Unable to resolve</p>
                <p className="mt-0.5">{resolveError}</p>
              </div>
            </div>
          )}

          <p className="text-xs text-slate-600">
            Provide a mandatory resolution note documenting what corrective actions were taken to
            resolve this exception.
          </p>

          <Field label="Resolution Note" required>
            <Textarea
              placeholder="e.g. Driver verified route detour due to roadworks; approved by dispatcher."
              value={resolutionNote}
              onChange={(e) => setResolutionNote(e.target.value)}
              rows={4}
              required
            />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
