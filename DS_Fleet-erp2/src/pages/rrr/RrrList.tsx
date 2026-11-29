import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Plus } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { StatusBadge, PriorityBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Card } from '@/components/ui/Card';
import { formatDate } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import {
  opsApi,
  extractResults,
  extractCount,
  type RRR,
} from '@/lib/opsApi';

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Draft', value: 'draft' },
  { label: 'Submitted', value: 'submitted' },
  { label: 'Approved', value: 'approved' },
  { label: 'In Progress', value: 'in_progress' },
  { label: 'Completed', value: 'completed' },
  { label: 'Cancelled', value: 'cancelled' },
  { label: 'Rejected', value: 'rejected' },
];

const PRIORITY_OPTIONS = [
  { label: 'All Priorities', value: '' },
  { label: 'Urgent', value: 'urgent' },
  { label: 'High', value: 'high' },
  { label: 'Normal', value: 'normal' },
  { label: 'Low', value: 'low' },
];

export function RrrList() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const [items, setItems] = useState<RRR[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 12;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');

  function load(signal?: AbortSignal) {
    setLoading(true);
    opsApi.rrrs
      .list(
        {
          page,
          page_size: pageSize,
          search: search || undefined,
          status: status || undefined,
          priority: priority || undefined,
        },
        signal,
      )
      .then((res) => {
        setItems(extractResults(res));
        setTotalCount(extractCount(res));
        setError(null);
      })
      .catch((err) => {
        if ((err as Error)?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Failed to load transport requisitions');
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, status, priority, search]);

  const summary = useMemo(() => {
    return {
      total: totalCount,
      draft: items.filter((r) => r.status === 'draft' || r.status === 'submitted').length,
      inProgress: items.filter((r) => r.status === 'approved' || r.status === 'job_created' || r.status === 'assigned' || r.status === 'dispatched').length,
      completed: items.filter((r) => r.status === 'completed').length,
    };
  }, [items, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  const columns: Column<RRR>[] = [
    {
      key: 'rrr_no',
      header: 'RRR #',
      render: (r) => (
        <div>
          <span className="font-semibold text-brand-800">{r.rrr_no}</span>
          {r.customer_reference && (
            <p className="text-[11px] text-slate-400">Ref: {r.customer_reference}</p>
          )}
        </div>
      ),
    },
    {
      key: 'customer',
      header: 'Customer',
      render: (r) => <p className="font-medium text-brand-950">{r.customer_name}</p>,
    },
    {
      key: 'route',
      header: 'Pickup → Destination',
      render: (r) => (
        <div className="max-w-[240px]">
          <p className="truncate text-[13px] text-slate-800">{r.pickup_location_name}</p>
          <p className="truncate text-xs text-slate-400">→ {r.destination_location_name}</p>
        </div>
      ),
    },
    {
      key: 'lines',
      header: 'Requisition Lines',
      render: (r) => {
        const totalQty = r.lines?.reduce((s, l) => s + (l.quantity || 1), 0) ?? 0;
        const vTypes = Array.from(new Set(r.lines?.map((l) => l.vehicle_type_name).filter(Boolean)));
        return (
          <div className="text-xs text-slate-600">
            <span className="font-medium text-slate-800">{totalQty} vehicle{totalQty !== 1 ? 's' : ''}</span>
            {vTypes.length > 0 && <p className="truncate text-[11px] text-slate-400">{vTypes.join(', ')}</p>}
          </div>
        );
      },
    },
    {
      key: 'required_at',
      header: 'Required Pickup',
      render: (r) => (
        <span className="text-xs text-slate-600">
          {r.required_at ? formatDate(r.required_at, 'short') : '—'}
        </span>
      ),
    },
    {
      key: 'priority',
      header: 'Priority',
      render: (r) => <PriorityBadge priority={r.priority || 'normal'} />,
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.status || 'draft'} />,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Transport Requisitions (RRR)"
        description="Customer transportation requests, volume commitments, and job generation pipelines."
        breadcrumbs={[{ label: 'Operations' }, { label: 'RRR' }]}
        actions={
          can('rrr:write') ? (
            <Button
              variant="primary"
              size="sm"
              icon={Plus}
              onClick={() => navigate('/app/rrr/new')}
            >
              New RRR
            </Button>
          ) : undefined
        }
      />

      {error && <Card className="mb-4 p-4 text-sm text-rose-700">{error}</Card>}

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Requisitions</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Draft / Pending</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.draft}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">In Progress</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">{summary.inProgress}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Completed</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.completed}</p>
        </Card>
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search RRR #, customer, reference..."
          className="sm:max-w-xs"
        />
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          options={STATUS_OPTIONS}
          className="sm:w-44"
        />
        <Select
          value={priority}
          onChange={(e) => {
            setPriority(e.target.value);
            setPage(1);
          }}
          options={PRIORITY_OPTIONS}
          className="sm:w-40"
        />
        {(search || status || priority) && (
          <button
            onClick={() => {
              setSearch('');
              setStatus('');
              setPriority('');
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
          data={items}
          keyField={(r) => r.id}
          onRowClick={(r) => navigate(`/app/rrr/${r.id}`)}
          loading={loading}
          pageSize={pageSize}
          emptyTitle="No requisitions found"
          emptyDescription="Create a transport requisition to request vehicles and allocate fleet resources."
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
