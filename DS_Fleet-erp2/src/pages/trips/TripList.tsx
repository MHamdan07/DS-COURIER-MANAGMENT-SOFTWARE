import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Truck } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import {
  opsApi,
  extractResults,
  extractCount,
  type Trip,
} from '@/lib/opsApi';
import { formatDate } from '@/lib/utils';
import { useAutoRefresh } from '@/lib/useAutoRefresh';

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Dispatched', value: 'dispatched' },
  { label: 'Started', value: 'started' },
  { label: 'In Transit', value: 'in_transit' },
  { label: 'Arrived', value: 'arrived' },
  { label: 'Delivered', value: 'delivered' },
  { label: 'Return Closed', value: 'return_closed' },
  { label: 'Verified', value: 'verified' },
  { label: 'Financially Closed', value: 'financially_closed' },
];

export function TripList() {
  const navigate = useNavigate();
  const [trips, setTrips] = useState<Trip[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load(signal?: AbortSignal) {
    setLoading(true);
    opsApi.trips
      .list(
        {
          page,
          page_size: pageSize,
          search: search || undefined,
          status: status || undefined,
        },
        signal,
      )
      .then((res) => {
        setTrips(extractResults(res));
        setTotalCount(extractCount(res));
        setError(null);
      })
      .catch((err) => {
        if ((err as Error)?.name !== 'AbortError') {
          setError(err.message ?? 'Failed to load trips');
        }
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, status, search]);

  // Auto-refresh: 45s interval, trigger on window focus
  useAutoRefresh({
    onRefresh: () => load(),
    intervalMs: 45000,
  });

  const summary = useMemo(() => {
    return {
      total: totalCount,
      active: trips.filter((t) => ['dispatched', 'started', 'in_transit', 'arrived'].includes(t.status)).length,
      delivered: trips.filter((t) => t.status === 'delivered' || t.status === 'return_closed').length,
      verified: trips.filter((t) => t.status === 'verified' || t.status === 'financially_closed').length,
    };
  }, [trips, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  const columns: Column<Trip>[] = [
    {
      key: 'trip_no',
      header: 'Trip #',
      render: (t) => <span className="font-semibold text-brand-800">{t.trip_no}</span>,
    },
    {
      key: 'job_no',
      header: 'Job #',
      render: (t) => <span className="text-slate-600 font-medium">{t.job_no}</span>,
    },
    {
      key: 'vehicle',
      header: 'Prime Mover',
      render: (t) => (
        <span className="text-slate-700 font-medium inline-flex items-center gap-1">
          <Truck size={12} className="text-slate-400" /> {t.vehicle_unit_no}
        </span>
      ),
    },
    {
      key: 'driver',
      header: 'Driver',
      render: (t) => <span className="text-slate-600">{t.driver_name || '—'}</span>,
    },
    {
      key: 'odometer',
      header: 'Start / End Odo',
      render: (t) => (
        <span className="text-xs font-mono text-slate-600">
          {t.start_odometer_km ? `${Number(t.start_odometer_km).toLocaleString()} km` : '—'} /{' '}
          {t.end_odometer_km ? `${Number(t.end_odometer_km).toLocaleString()} km` : '—'}
        </span>
      ),
    },
    {
      key: 'distance',
      header: 'Distance',
      align: 'right',
      render: (t) => (
        <span className="font-medium text-slate-800">
          {t.distance_km != null ? `${Number(t.distance_km).toLocaleString()} km` : '—'}
        </span>
      ),
    },
    {
      key: 'start_at',
      header: 'Start Time',
      render: (t) => (
        <span className="text-xs text-slate-500">
          {t.start_at ? formatDate(t.start_at, 'short') : 'Pending start'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (t) => <StatusBadge status={t.status} />,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Trips"
        description="Digital trip sheets covering vehicle execution, start/end odometers, and trip verification."
        breadcrumbs={[{ label: 'Operations' }, { label: 'Trips' }]}
      />

      {error && <Card className="mb-4 p-4 text-sm text-rose-700">{error}</Card>}

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Trips</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">In Transit / Active</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">{summary.active}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Delivered / Awaiting Verification</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.delivered}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Verified / Closed</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.verified}</p>
        </Card>
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search trip #, job #, driver..."
          className="sm:max-w-xs"
        />
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          options={STATUS_OPTIONS}
          className="sm:w-48"
        />
        {(search || status) && (
          <button
            onClick={() => {
              setSearch('');
              setStatus('');
              setPage(1);
            }}
            className="text-xs font-medium text-slate-500 hover:text-brand-700 sm:ml-auto"
          >
            Clear filters
          </button>
        )}
      </Toolbar>

      <Card>
        <DataTable
          columns={columns}
          data={trips}
          keyField={(t) => t.id}
          onRowClick={(t) => navigate(`/app/trips/${t.id}`)}
          loading={loading}
          pageSize={pageSize}
          emptyTitle="No trips found"
          emptyDescription="Trips are generated when planned dispatches are confirmed."
        />

        {totalCount > pageSize && (
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
            <div>
              Showing <span className="font-semibold">{(page - 1) * pageSize + 1}</span> to{' '}
              <span className="font-semibold">{Math.min(page * pageSize, totalCount)}</span> of{' '}
              <span className="font-semibold">{totalCount}</span> entries
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="xs"
                icon={ChevronLeft}
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <span className="px-2">
                Page {page} of {totalPages}
              </span>
              <Button
                variant="outline"
                size="xs"
                icon={ChevronRight}
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
