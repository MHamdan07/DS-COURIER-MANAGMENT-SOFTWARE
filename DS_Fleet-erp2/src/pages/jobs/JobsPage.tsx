import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LayoutGrid, List as ListIcon, Plus, ChevronLeft, ChevronRight } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import {
  opsApi,
  extractResults,
  extractCount,
  type Job,
} from '@/lib/opsApi';
import { JobListView } from './JobListView';
import { JobBoardView } from './JobBoardView';
import { JobDetailModal } from './components/JobDetailModal';
import { formatCurrency } from '@/lib/utils';
import { useAutoRefresh } from '@/lib/useAutoRefresh';

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'New', value: 'new' },
  { label: 'Ready', value: 'ready' },
  { label: 'Assigned', value: 'assigned' },
  { label: 'Dispatched', value: 'dispatched' },
  { label: 'In Transit', value: 'in_transit' },
  { label: 'Delivered', value: 'delivered' },
  { label: 'Trip Closed', value: 'trip_closed' },
  { label: 'Invoiced', value: 'invoiced' },
];

export function JobsPage() {
  const [view, setView] = useState<'board' | 'list'>('board');
  const navigate = useNavigate();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Selected job for detail modal
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [showDetail, setShowDetail] = useState(false);

  function load(signal?: AbortSignal) {
    setLoading(true);
    opsApi.jobs
      .list(
        {
          page,
          page_size: view === 'board' ? 100 : pageSize,
          search: search || undefined,
          status: status || undefined,
        },
        signal,
      )
      .then((res) => {
        setJobs(extractResults(res));
        setTotalCount(extractCount(res));
        setError(null);
      })
      .catch((err) => {
        if ((err as Error)?.name !== 'AbortError') {
          setError(err.message ?? 'Failed to load jobs');
        }
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, status, search, view]);

  // Auto-refresh: 45s interval, pause if detail modal is open, trigger on window focus
  useAutoRefresh({
    onRefresh: () => load(),
    intervalMs: 45000,
    isPaused: showDetail,
  });

  const summary = useMemo(() => {
    const totalCharges = jobs.reduce((s, j) => s + Number(j.total_charges || 0), 0);
    return {
      total: totalCount,
      pending: jobs.filter((j) => j.status === 'new' || j.status === 'ready').length,
      active: jobs.filter((j) => ['assigned', 'dispatched', 'in_transit'].includes(j.status)).length,
      revenue: totalCharges,
    };
  }, [jobs, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  function handleSelectJob(job: Job) {
    setSelectedJobId(job.id);
    setShowDetail(true);
  }

  return (
    <div>
      <PageHeader
        title="Jobs"
        description="Individual transport execution orders generated from transport requisitions."
        breadcrumbs={[{ label: 'Operations' }, { label: 'Jobs' }]}
        actions={
          <Button variant="primary" size="sm" icon={Plus} onClick={() => navigate('/app/rrr/new')}>
            New RRR
          </Button>
        }
      />

      {error && <Card className="mb-4 p-4 text-sm text-rose-700">{error}</Card>}

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Jobs</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">New / Ready</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-600">{summary.pending}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Dispatched / In Transit</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">{summary.active}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Page Total Charges</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">
            {formatCurrency(summary.revenue, { compact: true })}
          </p>
        </Card>
      </div>

      <div className="mb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <Toolbar className="mb-0 flex-1">
          <SearchInput
            value={search}
            onChange={(val) => {
              setSearch(val);
              setPage(1);
            }}
            placeholder="Search job #, customer..."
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
          {(search || status) && (
            <button
              onClick={() => {
                setSearch('');
                setStatus('');
                setPage(1);
              }}
              className="text-xs font-medium text-slate-500 hover:text-brand-700"
            >
              Clear filters
            </button>
          )}
        </Toolbar>

        <div className="flex items-center gap-2 self-end sm:self-auto">
          <Tabs
            tabs={[
              { id: 'board', label: 'Board' },
              { id: 'list', label: 'List' },
            ]}
            value={view}
            onChange={(v) => setView(v as 'list' | 'board')}
          />
          <div className="hidden items-center gap-1 rounded-lg bg-slate-100 p-0.5 sm:flex">
            <button
              onClick={() => setView('board')}
              className={`flex h-7 w-7 items-center justify-center rounded-md transition-colors ${
                view === 'board' ? 'bg-white text-brand-800 shadow-xs' : 'text-slate-400'
              }`}
            >
              <LayoutGrid size={14} />
            </button>
            <button
              onClick={() => setView('list')}
              className={`flex h-7 w-7 items-center justify-center rounded-md transition-colors ${
                view === 'list' ? 'bg-white text-brand-800 shadow-xs' : 'text-slate-400'
              }`}
            >
              <ListIcon size={14} />
            </button>
          </div>
        </div>
      </div>

      {view === 'list' ? (
        <div>
          <JobListView jobs={jobs} loading={loading} onSelectJob={handleSelectJob} />
          {totalCount > pageSize && (
            <div className="flex items-center justify-between border-t border-slate-100 bg-white px-4 py-3 rounded-b-xl text-xs text-slate-500">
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
        </div>
      ) : (
        <JobBoardView jobs={jobs} onSelectJob={handleSelectJob} />
      )}

      <JobDetailModal
        jobId={selectedJobId}
        open={showDetail}
        onClose={() => {
          setShowDetail(false);
          setSelectedJobId(null);
        }}
        onJobUpdated={() => load()}
      />
    </div>
  );
}
