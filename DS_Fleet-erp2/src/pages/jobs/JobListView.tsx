import { Card } from '@/components/ui/Card';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { StatusBadge } from '@/components/ui/Badge';
import type { Job } from '@/lib/opsApi';
import { formatCurrency, formatDateTime } from '@/lib/utils';

export function JobListView({
  jobs,
  loading,
  onSelectJob,
}: {
  jobs: Job[];
  loading?: boolean;
  onSelectJob: (job: Job) => void;
}) {
  const columns: Column<Job>[] = [
    {
      key: 'job_no',
      header: 'Job #',
      render: (j) => <span className="font-semibold text-brand-800">{j.job_no}</span>,
    },
    {
      key: 'customer',
      header: 'Customer',
      render: (j) => <span className="font-medium text-brand-950">{j.customer_name}</span>,
    },
    {
      key: 'route',
      header: 'Pickup → Delivery',
      render: (j) => (
        <div className="max-w-[240px]">
          <p className="truncate text-xs font-medium text-slate-800">{j.pickup_location_name}</p>
          <p className="truncate text-[11px] text-slate-400">→ {j.delivery_location_name}</p>
        </div>
      ),
    },
    {
      key: 'scheduled_pickup',
      header: 'Scheduled Pickup',
      render: (j) => (
        <span className="text-xs text-slate-600">
          {j.scheduled_pickup_at ? formatDateTime(j.scheduled_pickup_at) : '—'}
        </span>
      ),
    },
    {
      key: 'scheduled_delivery',
      header: 'Scheduled Delivery',
      render: (j) => (
        <span className="text-xs text-slate-600">
          {j.scheduled_delivery_at ? formatDateTime(j.scheduled_delivery_at) : '—'}
        </span>
      ),
    },
    {
      key: 'charges',
      header: 'Total Charges',
      align: 'right',
      render: (j) => (
        <span className="font-bold text-brand-900 font-mono text-xs">
          {formatCurrency(Number(j.total_charges || 0))}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (j) => <StatusBadge status={j.status} />,
    },
  ];

  return (
    <Card>
      <DataTable
        columns={columns}
        data={jobs}
        keyField={(j) => j.id}
        onRowClick={onSelectJob}
        loading={loading}
        pageSize={jobs.length || 10}
        emptyTitle="No jobs found"
        emptyDescription="Jobs are generated from an approved RRR. Open a requisition to submit it."
      />
    </Card>
  );
}
