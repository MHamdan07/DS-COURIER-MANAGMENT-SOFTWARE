import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Eye, User, ArrowRight } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { useToast } from '@/components/ui/Toast';
import { formatCurrency, formatDate } from '@/lib/format';
import { getErrorMessage } from '@/lib/errorUtils';
import { billingApi, type Invoice } from '@/lib/billingApi';
import { masterdataApi, type Customer } from '@/lib/masterdataApi';
import { useBranches } from '@/lib/useBranches';

const STATUS_OPTIONS = [
  { label: 'All Statuses', value: '' },
  { label: 'Draft', value: 'draft' },
  { label: 'Pending Approval', value: 'pending_approval' },
  { label: 'Approved', value: 'approved' },
  { label: 'Partially Paid', value: 'partially_paid' },
  { label: 'Paid', value: 'paid' },
  { label: 'Cancelled', value: 'cancelled' },
];

export function InvoicesPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { branches } = useBranches();

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [customerFilter, setCustomerFilter] = useState('');
  const [branchFilter, setBranchFilter] = useState('');

  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [invRes, custRes] = await Promise.all([
        billingApi.invoices.list({ page_size: 250 }, signal),
        masterdataApi.customers.list({ page_size: 250 }),
      ]);
      const invItems = Array.isArray(invRes) ? invRes : invRes.results || [];
      const custItems = Array.isArray(custRes) ? custRes : (custRes as { results?: Customer[] }).results || [];
      setInvoices(invItems);
      setCustomers(custItems);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError') {
        toast({
          type: 'error',
          title: 'Failed to load invoices',
          description: getErrorMessage(err, 'Unable to load invoice records.'),
        });
      }
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData]);

  const customerMap = useMemo(() => new Map(customers.map((c) => [c.id, c.name])), [customers]);

  // Client filtering
  const filteredInvoices = useMemo(() => {
    return invoices.filter((inv) => {
      if (statusFilter && inv.status !== statusFilter) return false;
      if (customerFilter && inv.customer !== customerFilter) return false;
      if (branchFilter && inv.branch !== branchFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const invNo = inv.invoice_no?.toLowerCase() || '';
        const cName = (customerMap.get(inv.customer) || '').toLowerCase();
        if (!invNo.includes(q) && !cName.includes(q)) return false;
      }
      return true;
    });
  }, [invoices, statusFilter, customerFilter, branchFilter, search, customerMap]);

  // KPI Calculations based strictly on filtered list (Rule 8)
  const totalBilled = useMemo(
    () => filteredInvoices.reduce((sum, i) => sum + (parseFloat(i.total_amount) || 0), 0),
    [filteredInvoices],
  );
  const totalTax = useMemo(
    () => filteredInvoices.reduce((sum, i) => sum + (parseFloat(i.tax_amount) || 0), 0),
    [filteredInvoices],
  );
  const draftCount = useMemo(
    () => filteredInvoices.filter((i) => i.status === 'draft').length,
    [filteredInvoices],
  );

  const columns: Column<Invoice>[] = [
    {
      key: 'invoice_no',
      header: 'Invoice #',
      sortable: true,
      accessor: (i) => i.invoice_no,
      render: (i) => (
        <Link
          to={`/app/finance/invoices/${i.id}`}
          className="font-mono text-xs font-semibold text-brand-700 hover:underline flex items-center gap-1"
        >
          {i.invoice_no}
        </Link>
      ),
    },
    {
      key: 'customer',
      header: 'Customer',
      render: (i) => (
        <Link
          to={`/app/customers/${i.customer}`}
          className="font-medium text-slate-800 hover:text-brand-600 text-xs flex items-center gap-1"
        >
          <User size={12} className="text-slate-400" />
          {customerMap.get(i.customer) || 'Customer'}
        </Link>
      ),
    },
    {
      key: 'invoice_date',
      header: 'Invoice Date',
      render: (i) => <span className="text-xs text-slate-600">{formatDate(i.invoice_date, 'short')}</span>,
    },
    {
      key: 'due_date',
      header: 'Due Date',
      render: (i) => <span className="text-xs text-slate-600">{formatDate(i.due_date, 'short')}</span>,
    },
    {
      key: 'billing_basis',
      header: 'Basis',
      render: (i) => <span className="text-xs text-slate-500 capitalize">{i.billing_basis.replace('_', ' ')}</span>,
    },
    {
      key: 'subtotal',
      header: 'Subtotal',
      align: 'right',
      render: (i) => <span className="font-mono text-xs text-slate-700">{formatCurrency(i.subtotal)}</span>,
    },
    {
      key: 'tax_amount',
      header: 'Sales Tax',
      align: 'right',
      render: (i) => <span className="font-mono text-xs text-slate-600">{formatCurrency(i.tax_amount)}</span>,
    },

    {
      key: 'total_amount',
      header: 'Total',
      align: 'right',
      sortable: true,
      accessor: (i) => parseFloat(i.total_amount) || 0,
      render: (i) => (
        <span className="font-mono text-xs font-bold text-slate-900">{formatCurrency(i.total_amount)}</span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (i) => <StatusBadge status={i.status} />,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (i) => (
        <Button
          size="xs"
          variant="ghost"
          icon={Eye}
          onClick={() => navigate(`/app/finance/invoices/${i.id}`)}
        >
          View
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Invoices"
        description="Comprehensive customer invoices registry, line totals, sales tax, and credit/debit adjustments."
        breadcrumbs={[{ label: 'Finance' }, { label: 'Invoices' }]}
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => navigate('/app/finance/billing')}
            >
              Billing Work Queue <ArrowRight size={14} className="ml-1" />
            </Button>
          </div>
        }
      />

      {/* KPI Highlights Bar */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Total Invoiced</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {formatCurrency(totalBilled)}
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Total Sales Tax</span>
          <span className="text-lg font-bold text-slate-800 font-mono mt-0.5 block">
            {formatCurrency(totalTax)}
          </span>
        </div>

        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Invoices Count</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {filteredInvoices.length} records
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Draft Invoices</span>
          <span className="text-lg font-bold text-amber-700 font-mono mt-0.5 block">
            {draftCount} pending submit
          </span>
        </div>
      </div>

      {/* Filters Toolbar */}
      <Toolbar className="flex-wrap gap-3">
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search by invoice no, customer..."
          className="w-full sm:w-64"
        />

        <Select
          className="w-48"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          options={STATUS_OPTIONS}
        />

        <Select
          className="w-52"
          value={customerFilter}
          onChange={(e) => setCustomerFilter(e.target.value)}
          options={[
            { label: 'All Customers', value: '' },
            ...customers.map((c) => ({ label: c.name, value: c.id })),
          ]}
        />

        <Select
          className="w-44"
          value={branchFilter}
          onChange={(e) => setBranchFilter(e.target.value)}
          options={[
            { label: 'All Branches', value: '' },
            ...branches.map((b) => ({ label: b.name, value: b.id })),
          ]}
        />
      </Toolbar>

      {/* Main Invoices Table */}
      <DataTable<Invoice>
        columns={columns}
        data={filteredInvoices}
        keyField={(i) => i.id}
        loading={loading}
        pageSize={15}
        emptyTitle="No invoices found"
        emptyDescription="Process closed jobs from the Billing Queue or generate rental invoices to populate records."
      />
    </div>
  );
}
export default InvoicesPage;
