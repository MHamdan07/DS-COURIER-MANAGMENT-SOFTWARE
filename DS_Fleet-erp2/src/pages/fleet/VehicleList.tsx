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
import { DataTable, type Column } from '@/components/ui/DataTable';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  extractCount,
  type Vehicle,
} from '@/lib/masterdataApi';
import { VehicleModal } from './components/NewVehicleModal';

const VEHICLE_STATUS_OPTIONS = [
  { label: 'Available', value: 'available' },
  { label: 'Assigned', value: 'assigned' },
  { label: 'On Trip', value: 'on_trip' },
  { label: 'In Workshop', value: 'in_workshop' },
  { label: 'Out of Service', value: 'out_of_service' },
  { label: 'Disposed', value: 'disposed' },
];

export function VehicleList() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [showNew, setShowNew] = useState(false);

  function load(_signal?: AbortSignal) {
    setLoading(true);
    masterdataApi.vehicles
      .list({
        page,
        page_size: pageSize,
        search: search || undefined,
        current_status: status || undefined,
      })
      .then((res) => {
        setVehicles(extractResults(res));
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

    const onFocus = () => load();
    window.addEventListener('focus', onFocus);
    return () => {
      ctrl.abort();
      window.removeEventListener('focus', onFocus);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, status, search]);

  const summary = useMemo(() => {
    return {
      total: totalCount,
      available: vehicles.filter((v) => v.current_status === 'available').length,
      assigned: vehicles.filter((v) => v.current_status === 'assigned' || v.current_status === 'on_trip').length,
      maintenance: vehicles.filter(
        (v) => v.current_status === 'in_workshop' || v.current_status === 'out_of_service'
      ).length,
    };
  }, [vehicles, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  const columns: Column<Vehicle>[] = [
    {
      key: 'unit',
      header: 'Unit',
      nowrap: true,
      render: (v) => (
        <div className="whitespace-nowrap font-mono">
          <p className="font-semibold text-brand-800 whitespace-nowrap">{v.unit_no}</p>
          <p className="text-xs text-slate-400 whitespace-nowrap">{v.registration_no}</p>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type / Category',
      render: (v) => (
        <div>
          <span className="font-medium text-slate-700">
            {v.vehicle_type_name
              ? `${v.vehicle_type_name}${v.vehicle_type_category ? ` (${v.vehicle_type_category})` : ''}`
              : v.vehicle_type_code}
          </span>
        </div>
      ),
    },
    {
      key: 'model',
      header: 'Make / Model',
      render: (v) => (
        <span className="text-slate-600">
          {[v.manufacturer, v.model].filter(Boolean).join(' ') || '—'}
          {v.year ? ` (${v.year})` : ''}
        </span>
      ),
    },
    {
      key: 'branch',
      header: 'Home Branch',
      render: (v) => <span className="text-slate-600 font-mono text-xs">{v.home_branch_code || '—'}</span>,
    },
    {
      key: 'odometer',
      header: 'Odometer',
      align: 'right',
      render: (v) => {
        const val = (v as any).latest_odometer_km ?? v.current_odometer_km;
        return val ? `${Number(val).toLocaleString()} km` : '0 km';
      },
    },
    {
      key: 'ownership',
      header: 'Ownership',
      render: (v) => (
        <span className="text-xs font-medium capitalize text-slate-600">
          {v.ownership_status || 'owned'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (v) => <StatusBadge status={v.current_status || 'available'} />,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Vehicles"
        description="Master fleet roster with live odometer, branch allocation, and compliance records."
        breadcrumbs={[{ label: 'Fleet' }, { label: 'Vehicles' }]}
        actions={
          can('fleet:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
              Add Vehicle
            </Button>
          ) : undefined
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Fleet</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Available</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">{summary.available}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">On Duty / Assigned</p>
          <p className="mt-1 font-display text-2xl font-bold text-sky-600">{summary.assigned}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Maintenance</p>
          <p className="mt-1 font-display text-2xl font-bold text-orange-600">{summary.maintenance}</p>
        </Card>
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search unit, plate, make..."
          className="sm:max-w-xs"
        />
        <Select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          options={VEHICLE_STATUS_OPTIONS}
          placeholder="All Statuses"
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
          data={vehicles}
          keyField={(v) => v.id}
          onRowClick={(v) => navigate(`/app/fleet/vehicles/${v.id}`)}
          loading={loading}
          emptyTitle="No vehicles found"
          emptyDescription="Add vehicles to the fleet to start scheduling assignments and tracking attachments."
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

      <VehicleModal
        open={showNew}
        onClose={() => setShowNew(false)}
        onSaved={() => load()}
      />
    </div>
  );
}
