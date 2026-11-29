import { useEffect, useMemo, useState, useCallback } from 'react';
import {
  BookOpen,
  Plus,
  Sparkles,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card, CardBody } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  financeApi,
  type GLAccount,
  type PostingRule,
  type AccountTypeEnum,
} from '@/lib/financeApi';
import { costsApi, type ExpenseCategory } from '@/lib/costsApi';
import { FinancialPeriodsTab } from '@/pages/admin/components/FinancialPeriodsTab';
import { TaxCodesTab } from '@/pages/admin/components/TaxCodesTab';

const ACCOUNT_TYPES: { label: string; value: AccountTypeEnum }[] = [
  { label: 'Asset', value: 'asset' },
  { label: 'Liability', value: 'liability' },
  { label: 'Equity', value: 'equity' },
  { label: 'Revenue', value: 'revenue' },
  { label: 'Expense', value: 'expense' },
];

const STANDARD_ACCOUNTS_SEED = [
  { account_code: '1010', name: 'Cash and Bank Clearing', account_type: 'asset' as const },
  { account_code: '1100', name: 'Accounts Receivable', account_type: 'asset' as const },
  { account_code: '1200', name: 'Driver Advances Receivable', account_type: 'asset' as const },
  { account_code: '1300', name: 'Parts & Materials Inventory', account_type: 'asset' as const },
  { account_code: '1500', name: 'Vehicles & Heavy Equipment', account_type: 'asset' as const },
  { account_code: '1510', name: 'Accumulated Depreciation - Vehicles', account_type: 'asset' as const },
  { account_code: '2100', name: 'Accounts Payable Clearing', account_type: 'liability' as const },
  { account_code: '2200', name: 'Sales Tax Payable', account_type: 'liability' as const },
  { account_code: '2300', name: 'Payroll & Driver Incentive Clearing', account_type: 'liability' as const },

  { account_code: '4100', name: 'Freight Logistics Revenue', account_type: 'revenue' as const },
  { account_code: '4200', name: 'Vehicle & Equipment Rental Revenue', account_type: 'revenue' as const },
  { account_code: '4900', name: 'Other Operating Revenue', account_type: 'revenue' as const },
  { account_code: '5100', name: 'Fuel Expense', account_type: 'expense' as const },
  { account_code: '5200', name: 'Trip Operating Expenses', account_type: 'expense' as const },
  { account_code: '5300', name: 'Driver Incentive Expense', account_type: 'expense' as const },
  { account_code: '5400', name: 'Maintenance & Repair Expense', account_type: 'expense' as const },
  { account_code: '5500', name: 'Depreciation Expense - Fleet Assets', account_type: 'expense' as const },
];

export function GeneralLedgerPage() {
  const { can, currentCompany, user } = useAuth();
  const toast = useToast();

  const canManagePeriods = can('finance:close_period') || can('platform:read') || can('platform:write');
  const canSeeTaxCodes = can('tax:manage') || can('billing:read') || can('finance:read') || can('platform:read');
  const [tab, setTab] = useState<'accounts' | 'rules' | 'periods' | 'tax-codes'>('accounts');

  // Accounts state
  const [accounts, setAccounts] = useState<GLAccount[]>([]);
  const [rules, setRules] = useState<PostingRule[]>([]);
  const [expenseCategories, setExpenseCategories] = useState<ExpenseCategory[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [eventFilter, setEventFilter] = useState('');

  // Modals
  const [showNewAccount, setShowNewAccount] = useState(false);
  const [showSeedModal, setShowSeedModal] = useState(false);
  const [showNewRule, setShowNewRule] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [seeding, setSeeding] = useState(false);

  // New Account form
  const [newCode, setNewCode] = useState('');
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState<AccountTypeEnum>('expense');
  const [newOracleRef, setNewOracleRef] = useState('');

  // New Rule form
  const [ruleEventType, setRuleEventType] = useState('trip_billing');
  const [ruleDebitAccount, setRuleDebitAccount] = useState('');
  const [ruleCreditAccount, setRuleCreditAccount] = useState('');
  const [ruleExpenseCategory, setRuleExpenseCategory] = useState('');

  const companyId = currentCompany?.id || user?.companies[0]?.id || '';

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [accRes, ruleRes, expRes] = await Promise.all([
        financeApi.glAccounts.list({ page_size: 250 }),
        financeApi.postingRules.list({ page_size: 250 }),
        costsApi.expenseCategories.list({ page_size: 200 }),
      ]);
      setAccounts(accRes.results || []);
      setRules(ruleRes.results || []);
      setExpenseCategories(Array.isArray(expRes) ? expRes : (expRes as { results?: ExpenseCategory[] }).results || []);
    } catch {
      toast({ type: 'error', title: 'Failed to load General Ledger data' });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Filtered Accounts
  const filteredAccounts = useMemo(() => {
    return accounts.filter((a) => {
      if (typeFilter && a.account_type !== typeFilter) return false;
      if (statusFilter && a.status !== statusFilter) return false;
      if (search) {
        const q = search.toLowerCase();
        if (!a.account_code.toLowerCase().includes(q) && !a.name.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [accounts, typeFilter, statusFilter, search]);

  // Summary Metrics strictly from active filtered accounts
  const accountSummary = useMemo(() => {
    const total = filteredAccounts.length;
    const assets = filteredAccounts.filter((a) => a.account_type === 'asset').length;
    const liabilities = filteredAccounts.filter((a) => a.account_type === 'liability').length;
    const revenues = filteredAccounts.filter((a) => a.account_type === 'revenue').length;
    const expenses = filteredAccounts.filter((a) => a.account_type === 'expense').length;
    return { total, assets, liabilities, revenues, expenses };
  }, [filteredAccounts]);

  // Filtered Rules
  const filteredRules = useMemo(() => {
    return rules.filter((r) => {
      if (eventFilter && r.event_type !== eventFilter) return false;
      return true;
    });
  }, [rules, eventFilter]);

  // Create Account Handler
  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCode.trim() || !newName.trim()) {
      toast({ type: 'error', title: 'Account Code and Name are required' });
      return;
    }
    setSubmitting(true);
    try {
      await financeApi.glAccounts.create({
        company: companyId,
        account_code: newCode.trim(),
        name: newName.trim(),
        account_type: newType,
        oracle_ref: newOracleRef.trim() || null,
        status: 'active',
      });
      toast({ type: 'success', title: 'GL Account created successfully' });
      setShowNewAccount(false);
      setNewCode('');
      setNewName('');
      setNewOracleRef('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not create GL account',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Seed Standard UAE Transport Chart Handler
  const handleSeedStandardAccounts = async () => {
    if (!companyId) {
      toast({ type: 'error', title: 'Active company required for seeding accounts' });
      return;
    }
    setSeeding(true);
    try {
      let createdCount = 0;
      for (const item of STANDARD_ACCOUNTS_SEED) {
        const exists = accounts.some((a) => a.account_code === item.account_code);
        if (!exists) {
          await financeApi.glAccounts.create({
            company: companyId,
            account_code: item.account_code,
            name: item.name,
            account_type: item.account_type,
            status: 'active',
          });
          createdCount++;
        }
      }
      toast({
        type: 'success',
        title: 'Chart of Accounts initialized',
        description: `Created ${createdCount} standard UAE transport accounts.`,
      });
      setShowSeedModal(false);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Seeding completed with notes',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSeeding(false);
    }
  };

  // Create Rule Handler
  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ruleDebitAccount || !ruleCreditAccount) {
      toast({ type: 'error', title: 'Both Debit and Credit accounts must be selected' });
      return;
    }
    setSubmitting(true);
    try {
      await financeApi.postingRules.create({
        company: companyId,
        event_type: ruleEventType as any,
        debit_gl_account: ruleDebitAccount,
        credit_gl_account: ruleCreditAccount,
        expense_category: ruleExpenseCategory || null,
        status: 'active',
      });
      toast({ type: 'success', title: 'Posting rule established' });
      setShowNewRule(false);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not create posting rule',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Account Columns
  const accountColumns: Column<GLAccount>[] = [
    {
      key: 'account_code',
      header: 'Code',
      render: (a) => <span className="font-mono text-xs font-bold text-brand-900">{a.account_code}</span>,
    },
    {
      key: 'name',
      header: 'Account Name',
      render: (a) => <span className="font-medium text-slate-800">{a.name}</span>,
    },
    {
      key: 'account_type',
      header: 'Type',
      render: (a) => {
        const toneMap: Record<AccountTypeEnum, 'brand' | 'success' | 'warning' | 'neutral' | 'danger'> = {
          asset: 'brand',
          liability: 'warning',
          equity: 'neutral',
          revenue: 'success',
          expense: 'danger',
        };
        return <Badge tone={toneMap[a.account_type] || 'neutral'}>{a.account_type.toUpperCase()}</Badge>;
      },
    },
    {
      key: 'oracle_ref',
      header: 'Oracle / ERP Ref',
      render: (a) => <span className="font-mono text-xs text-slate-500">{a.oracle_ref || '—'}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (a) => <StatusBadge status={a.status || 'active'} />,
    },
  ];

  // Posting Rule Columns
  const ruleColumns: Column<PostingRule>[] = [
    {
      key: 'event_type',
      header: 'Trigger Event',
      render: (r) => (
        <span className="font-mono text-xs font-semibold text-slate-800 uppercase">
          {r.event_type.replace(/_/g, ' ')}
        </span>
      ),
    },
    {
      key: 'expense_category',
      header: 'Specific Category',
      render: (r) => {
        if (r.charge_type) {
          return <Badge tone="brand">Charge: {r.charge_type}</Badge>;
        }
        const cat = expenseCategories.find((c) => c.id === r.expense_category);
        if (cat) {
          return <Badge tone="neutral">{cat.code} - {cat.name}</Badge>;
        }
        if (r.expense_category_code || r.expense_category_name) {
          const code = r.expense_category_code ? `${r.expense_category_code} - ` : '';
          return <Badge tone="neutral">{code}{r.expense_category_name || ''}</Badge>;
        }
        return <span className="text-xs text-slate-400">All / Default</span>;
      },
    },
    {
      key: 'debit',
      header: 'Debit Account',
      render: (r) => {
        const deb = accounts.find((a) => a.id === r.debit_gl_account);
        return (
          <span className="text-xs font-medium text-emerald-800">
            {deb ? `${deb.account_code} · ${deb.name}` : r.debit_gl_account_code || r.debit_gl_account}
          </span>
        );
      },
    },
    {
      key: 'credit',
      header: 'Credit Account',
      render: (r) => {
        const crd = accounts.find((a) => a.id === r.credit_gl_account);
        return (
          <span className="text-xs font-medium text-amber-800">
            {crd ? `${crd.account_code} · ${crd.name}` : r.credit_gl_account_code || r.credit_gl_account}
          </span>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.status || 'active'} />,
    },
  ];

  return (
    <div>
      <PageHeader
        title="General Ledger & Posting Rules"
        description="Unified chart of accounts, accounting mapping rules, and enterprise journal configurations."
        breadcrumbs={[{ label: 'Finance' }, { label: 'General Ledger' }]}
        actions={
          <div className="flex items-center gap-2">
            {can('finance:configure') && tab === 'accounts' && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  icon={Sparkles}
                  onClick={() => setShowSeedModal(true)}
                >
                  Seed Standard Chart
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  icon={Plus}
                  onClick={() => setShowNewAccount(true)}
                >
                  New GL Account
                </Button>
              </>
            )}

            {can('finance:configure') && tab === 'rules' && (
              <Button
                variant="primary"
                size="sm"
                icon={Plus}
                onClick={() => setShowNewRule(true)}
              >
                New Posting Rule
              </Button>
            )}
          </div>
        }
      />

      {/* KPI Cards calculated strictly from filtered list */}
      {tab === 'accounts' && (
        <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-5">
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Total Accounts</p>
            <p className="mt-1 font-display text-2xl font-bold text-slate-900">{accountSummary.total}</p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Asset Accounts</p>
            <p className="mt-1 font-display text-2xl font-bold text-brand-800">{accountSummary.assets}</p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Liabilities</p>
            <p className="mt-1 font-display text-2xl font-bold text-amber-700">{accountSummary.liabilities}</p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Revenue</p>
            <p className="mt-1 font-display text-2xl font-bold text-emerald-700">{accountSummary.revenues}</p>
          </Card>
          <Card className="px-4 py-3.5">
            <p className="text-xs font-medium text-slate-500">Operating Expenses</p>
            <p className="mt-1 font-display text-2xl font-bold text-rose-700">{accountSummary.expenses}</p>
          </Card>
        </div>
      )}

      {/* Main Tabs Card */}
      <Card className="mb-5">
        <Tabs
          className="px-5 pt-3"
          value={tab}
          onChange={(t) => setTab(t as 'accounts' | 'rules' | 'periods' | 'tax-codes')}
          tabs={[
            { id: 'accounts', label: 'Chart of Accounts', count: accounts.length },
            { id: 'rules', label: 'Automatic Posting Rules', count: rules.length },
            ...(canManagePeriods ? [{ id: 'periods', label: 'Financial Periods' }] : []),
            ...(canSeeTaxCodes ? [{ id: 'tax-codes', label: 'Sales Tax Codes' }] : []),
          ]}
        />

        {/* Tab 1: Chart of Accounts */}
        {tab === 'accounts' && (
          <CardBody className="p-0">
            <Toolbar>
              <div className="w-64">
                <SearchInput
                  value={search}
                  onChange={setSearch}
                  placeholder="Search code or account name..."
                />
              </div>
              <div className="w-48">
                <Select
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value)}
                  options={[
                    { label: 'All Account Types', value: '' },
                    ...ACCOUNT_TYPES,
                  ]}
                />
              </div>
              <div className="w-40">
                <Select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  options={[
                    { label: 'All Statuses', value: '' },
                    { label: 'Active', value: 'active' },
                    { label: 'Inactive', value: 'inactive' },
                  ]}
                />
              </div>
            </Toolbar>

            <DataTable
              columns={accountColumns}
              data={filteredAccounts}
              keyField={(a) => a.id}
              loading={loading}
              emptyTitle="No GL accounts found matching criteria."
            />
          </CardBody>
        )}

        {/* Tab 2: Posting Rules */}
        {tab === 'rules' && (
          <CardBody className="p-0">
            <Toolbar>
              <div className="w-56">
                <Select
                  value={eventFilter}
                  onChange={(e) => setEventFilter(e.target.value)}
                  options={[
                    { label: 'All Event Types', value: '' },
                    { label: 'Trip Billing', value: 'trip_billing' },
                    { label: 'Fuel Log', value: 'fuel_log' },
                    { label: 'Driver Advance', value: 'driver_advance' },
                    { label: 'Driver Incentive', value: 'driver_incentive' },
                    { label: 'Expense Approved', value: 'expense_approved' },
                    { label: 'Maintenance Job', value: 'maintenance_job' },
                    { label: 'Asset Depreciation', value: 'asset_depreciation' },
                  ]}
                />
              </div>
            </Toolbar>

            <DataTable
              columns={ruleColumns}
              data={filteredRules}
              keyField={(r) => r.id}
              loading={loading}
              emptyTitle="No automatic posting rules configured."
            />
          </CardBody>
        )}

        {/* Tab 3: Financial Periods */}
        {tab === 'periods' && canManagePeriods && (
          <CardBody className="p-5">
            <FinancialPeriodsTab />
          </CardBody>
        )}

        {/* Tab 4: Sales Tax Codes */}
        {tab === 'tax-codes' && canSeeTaxCodes && (
          <CardBody className="p-5">
            <TaxCodesTab readOnly={!can('tax:manage') && !can('platform:write')} />
          </CardBody>
        )}
      </Card>

      {/* New GL Account Modal */}
      <Modal
        open={showNewAccount}
        onClose={() => setShowNewAccount(false)}
        title="Create GL Account"
        subtitle="Add a general ledger account to the active chart of accounts."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewAccount(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateAccount} loading={submitting}>
              Create Account
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateAccount} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Account Code" required>
              <Input
                value={newCode}
                onChange={(e) => setNewCode(e.target.value)}
                placeholder="e.g. 5210"
                required
              />
            </Field>
            <Field label="Account Type" required>
              <Select
                value={newType}
                onChange={(e) => setNewType(e.target.value as AccountTypeEnum)}
                options={ACCOUNT_TYPES}
              />
            </Field>
          </div>

          <Field label="Account Name" required>
            <Input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. M-2 / Motorway Toll Expense"
              required
            />
          </Field>

          <Field label="Oracle Fusion / ERP Reference">
            <Input
              value={newOracleRef}
              onChange={(e) => setNewOracleRef(e.target.value)}
              placeholder="e.g. GL-01-5210-00"
            />
          </Field>
        </form>
      </Modal>

      {/* Seed Standard UAE Chart Modal */}
      <Modal
        open={showSeedModal}
        onClose={() => setShowSeedModal(false)}
        title="Seed UAE Transport Chart of Accounts"
        subtitle="Pre-populate 17 standard logistics & freight GL accounts."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowSeedModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleSeedStandardAccounts} loading={seeding}>
              Seed Standard Accounts Now
            </Button>
          </div>
        }
      >
        <div className="space-y-4 text-xs text-slate-600">
          <div className="flex items-start gap-3 rounded-lg bg-brand-50/70 p-3 text-brand-900 border border-brand-100">
            <BookOpen size={18} className="shrink-0 text-brand-700 mt-0.5" />
            <div>
              <p className="font-semibold">Standard UAE Fleet & Logistics Structure</p>
              <p className="mt-1">
                This will automatically populate standard Asset (Cash clearing, AR, Inventory, Vehicles, Depreciation),
                Liability (AP, Sales Tax Payable, Incentives clearing), Revenue (Freight, Rental), and Expense accounts (Fuel,
                Maintenance, Driver Incentives) matching transport accounting best practices.

              </p>
            </div>
          </div>

          <div className="rounded-lg bg-slate-50 p-3 border border-slate-200">
            <p className="font-semibold text-slate-700 mb-1">Backend Management Command Alternative:</p>
            <code className="block rounded bg-slate-900 p-2 font-mono text-[11px] text-emerald-400">
              python manage.py setup_example_chart --company-code {currentCompany?.code || 'ML'}
            </code>
          </div>

          <p className="text-slate-500 italic">
            Existing accounts with matching codes will not be duplicated or overwritten.
          </p>
        </div>
      </Modal>

      {/* New Posting Rule Modal */}
      <Modal
        open={showNewRule}
        onClose={() => setShowNewRule(false)}
        title="Create Automatic Posting Rule"
        subtitle="Configure standard double-entry rules triggered by operational transactions."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewRule(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateRule} loading={submitting}>
              Establish Rule
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateRule} className="space-y-4">
          <Field label="Trigger Event" required>
            <Select
              value={ruleEventType}
              onChange={(e) => setRuleEventType(e.target.value)}
              options={[
                { label: 'Trip Closed & Invoiced (Billing)', value: 'trip_billing' },
                { label: 'Fuel Transaction Logged', value: 'fuel_log' },
                { label: 'Driver Cash Advance Issued', value: 'driver_advance' },
                { label: 'Driver Incentive Approved', value: 'driver_incentive' },
                { label: 'Expense Approved', value: 'expense_approved' },
                { label: 'Maintenance Job Completed', value: 'maintenance_job' },
                { label: 'Fleet Asset Depreciation Run', value: 'asset_depreciation' },
              ]}
            />
          </Field>

          {ruleEventType === 'expense_approved' && (
            <Field label="Expense Category Specific (Optional)">
              <Select
                value={ruleExpenseCategory}
                onChange={(e) => setRuleExpenseCategory(e.target.value)}
                options={[
                  { label: 'All Categories (Default)', value: '' },
                  ...expenseCategories.map((c) => ({ label: `${c.code} - ${c.name}`, value: c.id })),
                ]}
              />
            </Field>
          )}

          <div className="grid grid-cols-2 gap-4">
            <Field label="Debit GL Account" required>
              <Select
                value={ruleDebitAccount}
                onChange={(e) => setRuleDebitAccount(e.target.value)}
                options={[
                  { label: 'Select Debit Account', value: '' },
                  ...accounts.map((a) => ({ label: `${a.account_code} - ${a.name}`, value: a.id })),
                ]}
                required
              />
            </Field>
            <Field label="Credit GL Account" required>
              <Select
                value={ruleCreditAccount}
                onChange={(e) => setRuleCreditAccount(e.target.value)}
                options={[
                  { label: 'Select Credit Account', value: '' },
                  ...accounts.map((a) => ({ label: `${a.account_code} - ${a.name}`, value: a.id })),
                ]}
                required
              />
            </Field>
          </div>
        </form>
      </Modal>
    </div>
  );
}
