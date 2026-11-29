import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, ChevronLeft, ChevronRight, Building } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { useAuth } from '@/lib/auth';
import { formatCurrency } from '@/lib/format';
import {
  masterdataApi,
  extractResults,
  extractCount,
  type Customer,
} from '@/lib/masterdataApi';
import { CustomerModal } from './components/CustomerModal';

export function CustomerList() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const [search, setSearch] = useState('');
  const [showNew, setShowNew] = useState(false);

  function load(_signal?: AbortSignal) {
    setLoading(true);
    masterdataApi.customers
      .list({
        page,
        page_size: pageSize,
        search: search || undefined,
      })
      .then((res) => {
        setCustomers(extractResults(res));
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
  }, [page, search]);

  const summary = useMemo(() => {
    const totalCredit = customers.reduce(
      (sum, c) => sum + (c.credit_limit ? parseFloat(c.credit_limit) : 0),
      0
    );
    return {
      total: totalCount,
      totalCredit,
    };
  }, [customers, totalCount]);

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  const columns: Column<Customer>[] = [
    {
      key: 'name',
      header: 'Customer / Shipper',
      render: (c) => (
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
            <Building size={16} />
          </span>
          <div>
            <p className="font-semibold text-brand-950">{c.name}</p>
            <p className="text-xs font-mono text-slate-400">{c.customer_code}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'tax_no',
      header: 'NTN / STRN',
      render: (c) => (
        <span className="font-mono text-xs text-slate-600">
          {c.ntn || c.strn || c.tax_registration_no || '—'}
        </span>
      ),
    },
    {
      key: 'branch',
      header: 'Scope',
      render: (c) => (
        <span className="text-xs text-slate-600">
          {c.owner_branch ? 'Branch Allocated' : 'Company-Wide'}
        </span>
      ),
    },
    {
      key: 'credit',
      header: 'Credit Limit',
      align: 'right',
      render: (c) => (
        <span className="font-medium text-slate-900">
          {c.credit_limit ? formatCurrency(c.credit_limit) : 'Unlimited / None'}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Customers & Shippers"
        description="Corporate accounts, commercial contracts, contacts, and approved freight rate tariffs."
        breadcrumbs={[{ label: 'Master Data' }, { label: 'Customers' }]}
        actions={
          (can('customers:write') || can('customers:create')) ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
              Add Customer
            </Button>
          ) : undefined
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-3">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Customer Accounts</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">{summary.total}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Credit Exposure Cap</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-600">
            {formatCurrency(summary.totalCredit, { compact: true })}
          </p>
        </Card>
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search customer name or code..."
          className="sm:max-w-xs"
        />
        {search && (
          <button
            onClick={() => {
              setSearch('');
              setPage(1);
            }}
            className="text-xs font-medium text-slate-500 hover:text-brand-700 sm:ml-auto"
          >
            Clear search
          </button>
        )}
      </Toolbar>

      <Card>
        <DataTable
          columns={columns}
          data={customers}
          keyField={(c) => c.id}
          onRowClick={(c) => navigate(`/app/customers/${c.id}`)}
          loading={loading}
          emptyTitle="No customers registered"
          emptyDescription="Onboard your first shipper to generate contracts, assign jobs, and invoice transports."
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

      <CustomerModal
        open={showNew}
        onClose={() => setShowNew(false)}
        onSaved={() => load()}
      />
    </div>
  );
}
