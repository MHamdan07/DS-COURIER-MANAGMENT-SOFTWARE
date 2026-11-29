import { useEffect, useMemo, useState, useCallback } from 'react';
import {
  RefreshCw,
  Building2,
  Store,
  ExternalLink,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Button } from '@/components/ui/Button';
import { Card, CardBody } from '@/components/ui/Card';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/ui/Toast';
import { formatCurrency, formatDate } from '@/lib/utils';
import {
  financeApi,
  type ARBalance,
  type APBalance,
} from '@/lib/financeApi';

export function BalancesPage() {
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<'ar' | 'ap'>('ar');
  const [arBalances, setArBalances] = useState<ARBalance[]>([]);
  const [apBalances, setApBalances] = useState<APBalance[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [arRes, apRes] = await Promise.all([
        financeApi.arBalances.list({ page_size: 250 }),
        financeApi.apBalances.list({ page_size: 250 }),
      ]);
      setArBalances(arRes.results || []);
      setApBalances(apRes.results || []);
    } catch {
      toast({ type: 'error', title: 'Failed to load subledger balances' });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Filtered AR
  const filteredAR = useMemo(() => {
    return arBalances.filter((b) => {
      if (search) {
        const q = search.toLowerCase();
        if (
          !b.customer_code.toLowerCase().includes(q) &&
          !b.customer_name.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [arBalances, search]);

  // Filtered AP
  const filteredAP = useMemo(() => {
    return apBalances.filter((b) => {
      if (search) {
        const q = search.toLowerCase();
        if (
          !b.vendor_code.toLowerCase().includes(q) &&
          !b.vendor_name.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [apBalances, search]);

  // Summary Metrics strictly computed from current filtered items
  const arSummary = useMemo(() => {
    const totalReceivables = filteredAR.reduce(
      (acc, b) => acc + (parseFloat(b.balance_amount || '0') || 0),
      0
    );
    const totalOverdue = filteredAR.reduce(
      (acc, b) => acc + (parseFloat(b.overdue_amount || '0') || 0),
      0
    );
    const overdueRate = totalReceivables > 0 ? (totalOverdue / totalReceivables) * 100 : 0;
    return { count: filteredAR.length, totalReceivables, totalOverdue, overdueRate };
  }, [filteredAR]);

  const apSummary = useMemo(() => {
    const totalPayables = filteredAP.reduce(
      (acc, b) => acc + (parseFloat(b.balance_amount || '0') || 0),
      0
    );
    return { count: filteredAP.length, totalPayables };
  }, [filteredAP]);

  const arColumns: Column<ARBalance>[] = [
    {
      key: 'customer_code',
      header: 'Customer Code',
      render: (b) => (
        <span className="font-mono text-xs font-bold text-brand-900">{b.customer_code}</span>
      ),
    },
    {
      key: 'customer_name',
      header: 'Customer Name',
      render: (b) => (
        <Link
          to={`/app/customers/${b.customer}`}
          className="font-medium text-slate-800 hover:text-brand-700 hover:underline flex items-center gap-1.5"
        >
          <Building2 size={13} className="text-slate-400" />
          <span>{b.customer_name}</span>
        </Link>
      ),
    },
    {
      key: 'current_amount',
      header: 'Current (Not Due)',
      align: 'right',
      render: (b) => (
        <span className="font-mono text-xs text-slate-700">
          {formatCurrency(parseFloat(b.current_amount || '0'))}
        </span>
      ),
    },
    {
      key: 'aging_1_30',
      header: '1–30 Days',
      align: 'right',
      render: (b) => {
        const val = parseFloat(b.aging_1_30 || '0');
        return (
          <span className={`font-mono text-xs ${val > 0 ? 'text-amber-700 font-medium' : 'text-slate-400'}`}>
            {formatCurrency(val)}
          </span>
        );
      },
    },
    {
      key: 'aging_31_60',
      header: '31–60 Days',
      align: 'right',
      render: (b) => {
        const val = parseFloat(b.aging_31_60 || '0');
        return (
          <span className={`font-mono text-xs ${val > 0 ? 'text-amber-800 font-semibold' : 'text-slate-400'}`}>
            {formatCurrency(val)}
          </span>
        );
      },
    },
    {
      key: 'aging_61_90',
      header: '61–90 Days',
      align: 'right',
      render: (b) => {
        const val = parseFloat(b.aging_61_90 || '0');
        return (
          <span className={`font-mono text-xs ${val > 0 ? 'text-rose-600 font-semibold' : 'text-slate-400'}`}>
            {formatCurrency(val)}
          </span>
        );
      },
    },
    {
      key: 'aging_90_plus',
      header: '90+ Days',
      align: 'right',
      render: (b) => {
        const val = parseFloat(b.aging_90_plus || '0');
        return (
          <span className={`font-mono text-xs ${val > 0 ? 'text-rose-700 font-bold' : 'text-slate-400'}`}>
            {formatCurrency(val)}
          </span>
        );
      },
    },
    {
      key: 'balance_amount',
      header: 'Total Outstanding',
      align: 'right',
      render: (b) => (
        <span className="font-mono text-xs font-bold text-slate-900">
          {formatCurrency(parseFloat(b.balance_amount || '0'))}
        </span>
      ),
    },
    {
      key: 'overdue_amount',
      header: 'Overdue Amount',
      align: 'right',
      render: (b) => {
        const val = parseFloat(b.overdue_amount || '0');
        return (
          <span className={`font-mono text-xs font-semibold ${val > 0 ? 'text-rose-600' : 'text-slate-500'}`}>
            {formatCurrency(val)}
          </span>
        );
      },
    },
    {
      key: 'as_of',
      header: 'As Of',
      render: (b) => (
        <span className="text-xs text-slate-500">{formatDate(b.as_of, 'short')}</span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (b) => (
        <Link
          to={`/app/customers/${b.customer}`}
          className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline"
        >
          <span>360 View</span>
          <ExternalLink size={12} />
        </Link>
      ),
    },
  ];

  const apColumns: Column<APBalance>[] = [
    {
      key: 'vendor_code',
      header: 'Vendor Code',
      render: (b) => (
        <span className="font-mono text-xs font-bold text-brand-900">{b.vendor_code}</span>
      ),
    },
    {
      key: 'vendor_name',
      header: 'Vendor Name',
      render: (b) => (
        <Link
          to={`/app/vendors`}
          className="font-medium text-slate-800 hover:text-brand-700 hover:underline flex items-center gap-1.5"
        >
          <Store size={13} className="text-slate-400" />
          <span>{b.vendor_name}</span>
        </Link>
      ),
    },
    {
      key: 'balance_amount',
      header: 'Payable Balance',
      align: 'right',
      render: (b) => (
        <span className="font-mono text-xs font-bold text-slate-900">
          {formatCurrency(parseFloat(b.balance_amount || '0'))}
        </span>
      ),
    },
    {
      key: 'as_of',
      header: 'As Of',
      render: (b) => (
        <span className="text-xs text-slate-500">{formatDate(b.as_of, 'short')}</span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: () => (
        <Link
          to={`/app/vendors`}
          className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline"
        >
          <span>Vendor Master</span>
          <ExternalLink size={12} />
        </Link>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="AR & AP Balances"
        description="Subledger aging, customer trade receivables, and vendor trade payables."
        breadcrumbs={[{ label: 'Finance' }, { label: 'Balances' }]}
        actions={
          <Button variant="outline" size="sm" icon={RefreshCw} onClick={() => loadData()}>
            Refresh Balances
          </Button>
        }
      />

      {/* KPI Cards */}
      {activeTab === 'ar' ? (
        <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Debtor Accounts</p>
            <p className="mt-1 font-display text-2xl font-bold text-slate-900">{arSummary.count}</p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Total Outstanding AR</p>
            <p className="mt-1 font-display text-2xl font-bold text-brand-800">
              {formatCurrency(arSummary.totalReceivables)}
            </p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Overdue Invoices</p>
            <p className="mt-1 font-display text-2xl font-bold text-rose-600">
              {formatCurrency(arSummary.totalOverdue)}
            </p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Overdue Rate</p>
            <p className="mt-1 font-display text-2xl font-bold text-slate-800">
              {arSummary.overdueRate.toFixed(1)}%
            </p>
          </Card>
        </div>
      ) : (
        <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-3">
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Creditor Accounts</p>
            <p className="mt-1 font-display text-2xl font-bold text-slate-900">{apSummary.count}</p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Total Outstanding AP</p>
            <p className="mt-1 font-display text-2xl font-bold text-amber-700">
              {formatCurrency(apSummary.totalPayables)}
            </p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Net Working Capital Position</p>
            <p className="mt-1 font-display text-2xl font-bold text-brand-900">
              {formatCurrency(arSummary.totalReceivables - apSummary.totalPayables)}
            </p>
          </Card>
        </div>
      )}

      <Card className="mb-5">
        <Tabs
          className="px-5 pt-3"
          value={activeTab}
          onChange={(t) => setActiveTab(t as 'ar' | 'ap')}
          tabs={[
            { id: 'ar', label: 'Accounts Receivable (Customers)', count: arBalances.length },
            { id: 'ap', label: 'Accounts Payable (Vendors)', count: apBalances.length },
          ]}
        />

        <CardBody className="p-0">
          <Toolbar>
            <div className="w-72">
              <SearchInput
                value={search}
                onChange={setSearch}
                placeholder={activeTab === 'ar' ? 'Search customer code or name...' : 'Search vendor code or name...'}
              />
            </div>
          </Toolbar>

          {activeTab === 'ar' ? (
            <DataTable
              columns={arColumns}
              data={filteredAR}
              keyField={(b) => b.id}
              loading={loading}
              emptyTitle="No customer receivable balances found."
            />
          ) : (
            <DataTable
              columns={apColumns}
              data={filteredAP}
              keyField={(b) => b.id}
              loading={loading}
              emptyTitle="No vendor payable balances found."
            />
          )}
        </CardBody>
      </Card>
    </div>
  );
}
