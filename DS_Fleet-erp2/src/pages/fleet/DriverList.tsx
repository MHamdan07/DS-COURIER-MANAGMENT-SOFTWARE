import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, ChevronLeft, ChevronRight } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge } from '@/components/ui/Badge';
import { Avatar } from '@/components/ui/Avatar';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  extractCount,
  type Driver,
} from '@/lib/masterdataApi';
import { DriverModal } from './components/NewDriverModal';

const AVATAR_COLORS = ['#365D90', '#0D9488', '#B45309', '#7C3AED', '#0284C7', '#BE123C'];

export function DriverList() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [showNew, setShowNew] = useState(false);

  function load(_signal?: AbortSignal) {
    setLoading(true);
    masterdataApi.drivers
      .list({
        page,
        page_size: pageSize,
        search: search || undefined,
        status: status || undefined,
      })
      .then((res) => {
        setDrivers(extractResults(res));
        setTotalCount(extractCount(res));
      })
      .catch((err) => {
        if ((err as Error)?.name !== 'AbortError') void err;
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, status, search]);

  const summary = useMemo(() => {
    return {
      total: totalCount,
      active: drivers.filter((d) => d.status === 'active').length,
      inactive: drivers.filter((d) => d.status === 'suspended' || d.status === 'left').length,
    };
  }, [drivers, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  const columns: Column<Driver>[] = [
    {
      key: 'name',
      header: 'Driver',
      render: (d) => (
        <div className="flex items-center gap-2.5">
          <Avatar
            name={d.full_name}
            color={AVATAR_COLORS[d.id.charCodeAt(0) % AVATAR_COLORS.length]}
            size="sm"
          />
          <div>
            <p className="font-semibold text-brand-950">{d.full_name}</p>
            <p className="text-xs font-mono text-slate-400">{d.employee_code}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'cnic',
      header: 'CNIC',
      render: (d) => <span className="font-mono text-xs text-slate-700">{d.cnic || '—'}</span>,
    },
    {
      key: 'phone',
      header: 'Phone / Contact',
      render: (d) => <span className="text-slate-600">{d.phone || '—'}</span>,
    },
    {
      key: 'branch',
      header: 'Home Branch',
      render: (d) => <span className="font-mono text-xs text-slate-600">{d.home_branch_code || '—'}</span>,
    },
    {
      key: 'address',
      header: 'Address',
      render: (d) => <span className="truncate text-xs text-slate-500 max-w-[200px] block">{d.address || '—'}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (d) => <StatusBadge status={d.status || 'active'} />,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Drivers"
        description="Driver roster with licensing compliance, vehicle assignments, and safety incidents."
        breadcrumbs={[{ label: 'Fleet' }, { label: 'Drivers' }]}
        actions={
          can('drivers:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
              Add Driver
            </Button>
          ) : undefined
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-3">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Drivers</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Status</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.active}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Inactive / On Leave</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-500">{summary.inactive}</p>
        </Card>
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search name, driver code, CNIC, phone..."
          className="sm:max-w-xs"
        />
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          options={[
            { label: 'Active', value: 'active' },
            { label: 'Suspended', value: 'suspended' },
            { label: 'Left', value: 'left' },
          ]}
          placeholder="All Statuses"
          className="sm:w-44"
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
          data={drivers}
          keyField={(d) => d.id}
          onRowClick={(d) => navigate(`/app/fleet/drivers/${d.id}`)}
          loading={loading}
          emptyTitle="No drivers found"
          emptyDescription="Add drivers to manage vehicle assignments, licenses, and safety compliance records."
        />

        {/* Server Pagination */}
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

      <DriverModal
        open={showNew}
        onClose={() => setShowNew(false)}
        onSaved={() => load()}
      />
    </div>
  );
}
