import { useEffect, useMemo, useState, useCallback } from 'react';
import {
  AlertTriangle,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDate } from '@/lib/utils';
import {
  financeApi,
  type Posting,
  type FinancialPostingStatusEnum,
} from '@/lib/financeApi';

const STATUS_OPTIONS: { label: string; value: FinancialPostingStatusEnum | '' }[] = [
  { label: 'All Statuses', value: '' },
  { label: 'Accepted (Posted)', value: 'accepted' },
  { label: 'Pending', value: 'pending' },
  { label: 'Sent to Oracle', value: 'sent' },
  { label: 'Failed', value: 'failed' },
];

export function PostingsPage() {
  const { can } = useAuth();
  const toast = useToast();

  const [postings, setPostings] = useState<Posting[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [sourceTypeFilter, setSourceTypeFilter] = useState('');

  // Detail Modal & Action
  const [selectedPosting, setSelectedPosting] = useState<Posting | null>(null);
  const [retrying, setRetrying] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await financeApi.postings.list({ page_size: 250 });
      setPostings(res.results || []);
    } catch {
      toast({ type: 'error', title: 'Failed to load journal postings' });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Filtered Postings
  const filteredPostings = useMemo(() => {
    return postings.filter((p) => {
      if (statusFilter && p.status !== statusFilter) return false;
      if (sourceTypeFilter && p.source_type !== sourceTypeFilter) return false;
      if (search) {
        const q = search.toLowerCase();
        if (
          !p.posting_no.toLowerCase().includes(q) &&
          !p.source_type.toLowerCase().includes(q) &&
          !(p.oracle_batch_ref && p.oracle_batch_ref.toLowerCase().includes(q))
        ) {
          return false;
        }
      }
      return true;
    });
  }, [postings, statusFilter, sourceTypeFilter, search]);

  // Summary Metrics strictly computed from current filtered postings
  const summary = useMemo(() => {
    const totalCount = filteredPostings.length;
    const totalDebit = filteredPostings.reduce((acc, p) => acc + (parseFloat(p.total_debit || '0') || 0), 0);
    const totalCredit = filteredPostings.reduce((acc, p) => acc + (parseFloat(p.total_credit || '0') || 0), 0);
    const failedCount = filteredPostings.filter((p) => p.status === 'failed').length;
    const acceptedCount = filteredPostings.filter((p) => p.status === 'accepted').length;

    return { totalCount, totalDebit, totalCredit, failedCount, acceptedCount };
  }, [filteredPostings]);

  // Check if selected posting is balanced
  const isSelectedBalanced = useMemo(() => {
    if (!selectedPosting) return true;
    const deb = parseFloat(selectedPosting.total_debit || '0');
    const crd = parseFloat(selectedPosting.total_credit || '0');
    return Math.abs(deb - crd) < 0.01;
  }, [selectedPosting]);

  // Retry Failed Posting Handler
  const handleRetryPosting = async () => {
    if (!selectedPosting) return;
    setRetrying(true);
    try {
      const updated = await financeApi.postings.retry(selectedPosting.id);
      toast({ type: 'success', title: 'Posting queued for re-transmission' });
      setSelectedPosting(updated);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Retry failed',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setRetrying(false);
    }
  };

  const columns: Column<Posting>[] = [
    {
      key: 'posting_no',
      header: 'Posting #',
      render: (p) => (
        <button
          onClick={() => setSelectedPosting(p)}
          className="font-mono text-xs font-bold text-brand-700 hover:underline text-left"
        >
          {p.posting_no}
        </button>
      ),
    },
    {
      key: 'source_type',
      header: 'Source Module',
      render: (p) => (
        <span className="font-semibold text-xs text-slate-800 uppercase tracking-wider">
          {p.source_type.replace(/_/g, ' ')}
        </span>
      ),
    },
    {
      key: 'posting_date',
      header: 'Posting Date',
      render: (p) => <span className="text-xs text-slate-600">{formatDate(p.posting_date, 'short')}</span>,
    },
    {
      key: 'period',
      header: 'Period',
      render: (p) => <span className="text-xs text-slate-600">{p.financial_period_name || '—'}</span>,
    },
    {
      key: 'total_debit',
      header: 'Total Debit',
      align: 'right',
      render: (p) => (
        <span className="font-mono text-xs font-semibold text-emerald-700">
          {formatCurrency(parseFloat(p.total_debit || '0'))}
        </span>
      ),
    },
    {
      key: 'total_credit',
      header: 'Total Credit',
      align: 'right',
      render: (p) => (
        <span className="font-mono text-xs font-semibold text-amber-700">
          {formatCurrency(parseFloat(p.total_credit || '0'))}
        </span>
      ),
    },
    {
      key: 'balanced',
      header: 'Balanced',
      render: (p) => {
        if (p.status === 'failed') {
          return <Badge tone="danger">FAILED</Badge>;
        }
        const deb = parseFloat(p.total_debit || '0');
        const crd = parseFloat(p.total_credit || '0');
        if (deb === 0 && crd === 0) {
          return <Badge tone="warning">NO LINES</Badge>;
        }
        const balanced = Math.abs(deb - crd) < 0.01;
        return (
          <Badge tone={balanced ? 'success' : 'danger'}>
            {balanced ? 'BALANCED' : 'UNBALANCED'}
          </Badge>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      render: (p) => (
        <div>
          <StatusBadge status={p.status} />
          {p.error_message && (
            <p className="mt-1 text-[11px] text-rose-600 line-clamp-1 max-w-[180px]" title={p.error_message}>
              {p.error_message}
            </p>
          )}
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Journal Postings"
        description="Double-entry journal records, GL posting balances, and ERP sync status."
        breadcrumbs={[{ label: 'Finance' }, { label: 'Postings' }]}
        actions={
          <Button variant="outline" size="sm" icon={RefreshCw} onClick={() => loadData()}>
            Refresh Postings
          </Button>
        }
      />

      {/* Summary KPI Cards strictly computed from active filtered set */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Postings</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-900">{summary.totalCount}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Debits</p>
          <p className="mt-1 font-display text-2xl font-bold text-emerald-700">
            {formatCurrency(summary.totalDebit)}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Total Credits</p>
          <p className="mt-1 font-display text-2xl font-bold text-amber-700">
            {formatCurrency(summary.totalCredit)}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Accepted</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-800">{summary.acceptedCount}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Failed / Rejected</p>
          <p className="mt-1 font-display text-2xl font-bold text-rose-600">{summary.failedCount}</p>
        </Card>
      </div>

      <Card>
        <Toolbar>
          <div className="w-64">
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search posting # or batch ref..."
            />
          </div>
          <div className="w-48">
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              options={STATUS_OPTIONS}
            />
          </div>
          <div className="w-48">
            <Select
              value={sourceTypeFilter}
              onChange={(e) => setSourceTypeFilter(e.target.value)}
              options={[
                { label: 'All Source Types', value: '' },
                { label: 'Invoice (Billing)', value: 'invoice' },
                { label: 'Fuel Transaction', value: 'fuel' },
                { label: 'Expense Claim', value: 'expense' },
                { label: 'Driver Cash Advance', value: 'advance' },
                { label: 'Driver Incentive', value: 'incentive' },
                { label: 'Asset Depreciation', value: 'depreciation' },
              ]}
            />
          </div>
        </Toolbar>

        <DataTable
          columns={columns}
          data={filteredPostings}
          keyField={(p) => p.id}
          loading={loading}
          emptyTitle="No journal postings found matching filters."
        />
      </Card>

      {/* Posting Detail Drawer / Modal */}
      {selectedPosting && (
        <Modal
          open={Boolean(selectedPosting)}
          onClose={() => setSelectedPosting(null)}
          title={`Journal Posting: ${selectedPosting.posting_no}`}
          subtitle={`Source: ${selectedPosting.source_type.toUpperCase()} · Period: ${selectedPosting.financial_period_name || '—'}`}
          size="xl"
          footer={
            <div className="flex w-full items-center justify-between">
              <div className="flex items-center gap-2">
                {isSelectedBalanced ? (
                  <span className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-md border border-emerald-200">
                    <ShieldCheck size={14} />
                    Balanced Entry (Debits = Credits)
                  </span>
                ) : (
                  <span className="flex items-center gap-1.5 text-xs font-semibold text-rose-700 bg-rose-50 px-2.5 py-1 rounded-md border border-rose-200">
                    <ShieldAlert size={14} />
                    Out of Balance Warning!
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2">
                {selectedPosting.status === 'failed' && can('finance:post') && (
                  <Button
                    variant="danger"
                    size="sm"
                    icon={RefreshCw}
                    onClick={handleRetryPosting}
                    loading={retrying}
                  >
                    Retry Posting
                  </Button>
                )}
                <Button variant="secondary" onClick={() => setSelectedPosting(null)}>
                  Close
                </Button>
              </div>
            </div>
          }
        >
          <div className="space-y-4">
            {/* Error Message banner if failed */}
            {selectedPosting.status === 'failed' && selectedPosting.error_message && (
              <div className="flex items-start gap-2.5 rounded-lg bg-rose-50 p-3.5 text-xs text-rose-800 border border-rose-200">
                <AlertTriangle size={16} className="shrink-0 text-rose-600 mt-0.5" />
                <div>
                  <p className="font-semibold">Transmission / Posting Failure</p>
                  <p className="mt-0.5 font-mono text-[11px]">{selectedPosting.error_message}</p>
                </div>
              </div>
            )}

            {/* Header metadata grid */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 rounded-lg bg-slate-50 p-3.5 text-xs border border-slate-200">
              <div>
                <p className="font-medium text-slate-500">Posting Date</p>
                <p className="mt-0.5 font-semibold text-slate-800">{formatDate(selectedPosting.posting_date, 'long')}</p>
              </div>
              <div>
                <p className="font-medium text-slate-500">Currency</p>
                <p className="mt-0.5 font-semibold text-slate-800">{selectedPosting.currency_code || 'PKR'}</p>
              </div>
              <div>
                <p className="font-medium text-slate-500">Oracle Batch Ref</p>
                <p className="mt-0.5 font-mono text-slate-700">{selectedPosting.oracle_batch_ref || '—'}</p>
              </div>
              <div>
                <p className="font-medium text-slate-500">Transmission Status</p>
                <div className="mt-0.5">
                  <StatusBadge status={selectedPosting.status} />
                </div>
              </div>
            </div>

            {/* Posting Lines Table */}
            <div>
              <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
                Double-Entry Lines ({selectedPosting.lines?.length || 0})
              </h4>
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 font-semibold border-b border-slate-200">
                    <tr>
                      <th className="p-2.5">GL Account</th>
                      <th className="p-2.5">Allocation Entity</th>
                      <th className="p-2.5">Description</th>
                      <th className="p-2.5 text-right">Debit</th>
                      <th className="p-2.5 text-right">Credit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(selectedPosting.lines || []).map((l, idx) => (
                      <tr key={l.id || idx} className="hover:bg-slate-50/50">
                        <td className="p-2.5 font-mono text-xs text-brand-900">
                          <span className="font-bold">{l.gl_account_code}</span>
                          {l.gl_account_name && (
                            <span className="font-normal text-slate-600"> · {l.gl_account_name}</span>
                          )}
                        </td>
                        <td className="p-2.5 text-slate-600">
                          {l.vehicle_unit_no && <span className="mr-1.5 font-medium text-slate-800">Veh: {l.vehicle_unit_no}</span>}
                          {l.cost_centre_code && <span className="mr-1.5 text-slate-500">CC: {l.cost_centre_code}</span>}
                          {l.customer_code && <span className="mr-1.5 text-slate-700">Cust: {l.customer_code}</span>}
                          {l.vendor_code && <span className="text-slate-700">Ven: {l.vendor_code}</span>}
                          {!l.vehicle_unit_no && !l.cost_centre_code && !l.customer_code && !l.vendor_code && '—'}
                        </td>
                        <td className="p-2.5 text-slate-600">
                          {l.description ? (
                            selectedPosting.source_document_number && !l.description.includes(selectedPosting.source_document_number)
                              ? `${l.description} (${selectedPosting.source_document_number})`
                              : l.description
                          ) : (selectedPosting.source_document_number || '—')}
                        </td>
                        <td className="p-2.5 text-right font-mono font-medium text-emerald-700">
                          {parseFloat(l.debit || '0') > 0 ? formatCurrency(parseFloat(l.debit)) : '—'}
                        </td>
                        <td className="p-2.5 text-right font-mono font-medium text-amber-700">
                          {parseFloat(l.credit || '0') > 0 ? formatCurrency(parseFloat(l.credit)) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot className="bg-slate-50/80 font-bold border-t border-slate-200">
                    <tr>
                      <td colSpan={3} className="p-2.5 text-right uppercase tracking-wider text-slate-600">
                        Total Sum
                      </td>
                      <td className="p-2.5 text-right font-mono text-emerald-700 text-sm">
                        {formatCurrency(parseFloat(selectedPosting.total_debit || '0'))}
                      </td>
                      <td className="p-2.5 text-right font-mono text-amber-700 text-sm">
                        {formatCurrency(parseFloat(selectedPosting.total_credit || '0'))}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
