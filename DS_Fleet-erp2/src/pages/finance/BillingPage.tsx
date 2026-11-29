import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  FileText,
  Plus,
  Calendar,
  Building,
  CheckSquare,
  Square,
  ExternalLink,
  ArrowRight,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, getCompanyToday } from '@/lib/format';
import { getErrorMessage } from '@/lib/errorUtils';
import { opsApi, type Job } from '@/lib/opsApi';
import {
  billingApi,
  type BillingBasis,
} from '@/lib/billingApi';
import {
  masterdataApi,
  type Customer,
  type Contract,
} from '@/lib/masterdataApi';
import { useBranches } from '@/lib/useBranches';
import { useAutoRefresh } from '@/lib/useAutoRefresh';

export function BillingPage() {
  const navigate = useNavigate();
  const { can, user } = useAuth();
  const toast = useToast();
  const { branches } = useBranches();

  // Closed jobs awaiting billing
  const [jobs, setJobs] = useState<Job[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // Filters
  const [search, setSearch] = useState('');
  const [customerFilter, setCustomerFilter] = useState('');
  const [branchFilter, setBranchFilter] = useState('');

  // Selected jobs for batch invoice creation
  const [selectedJobIds, setSelectedJobIds] = useState<Set<string>>(new Set());

  // Modals
  const [fromJobsModalOpen, setFromJobsModalOpen] = useState(false);
  const [fromJobsInvoiceDate, setFromJobsInvoiceDate] = useState(() => getCompanyToday());
  const [fromJobsBasis, setFromJobsBasis] = useState<'job' | 'trip'>('job');
  const [fromJobsIdKey, setFromJobsIdKey] = useState<string>(() => crypto.randomUUID());

  const [monthlyModalOpen, setMonthlyModalOpen] = useState(false);
  const [monthlyPeriodFrom, setMonthlyPeriodFrom] = useState('');
  const [monthlyPeriodTo, setMonthlyPeriodTo] = useState('');
  const [monthlyInvoiceDate, setMonthlyInvoiceDate] = useState(() => getCompanyToday());
  const [monthlyIdKey, setMonthlyIdKey] = useState<string>(() => crypto.randomUUID());

  const [rentalModalOpen, setRentalModalOpen] = useState(false);
  const [rentalContractId, setRentalContractId] = useState('');
  const [rentalBranchId, setRentalBranchId] = useState('');
  const [rentalPeriodFrom, setRentalPeriodFrom] = useState('');
  const [rentalPeriodTo, setRentalPeriodTo] = useState('');
  const [rentalInvoiceDate, setRentalInvoiceDate] = useState(() => getCompanyToday());
  const [rentalIdKey, setRentalIdKey] = useState<string>(() => crypto.randomUUID());

  const [blankModalOpen, setBlankModalOpen] = useState(false);
  const [blankCustomerId, setBlankCustomerId] = useState('');
  const [blankBranchId, setBlankBranchId] = useState('');
  const [blankBasis, setBlankBasis] = useState<BillingBasis>('job');
  const [blankInvoiceDate, setBlankInvoiceDate] = useState(() => getCompanyToday());
  const [blankContractId, setBlankContractId] = useState('');
  const [blankIdKey, setBlankIdKey] = useState<string>(() => crypto.randomUUID());

  useEffect(() => {
    if (fromJobsModalOpen) setFromJobsIdKey(crypto.randomUUID());
  }, [fromJobsModalOpen]);

  useEffect(() => {
    if (monthlyModalOpen) setMonthlyIdKey(crypto.randomUUID());
  }, [monthlyModalOpen]);

  useEffect(() => {
    if (rentalModalOpen) setRentalIdKey(crypto.randomUUID());
  }, [rentalModalOpen]);

  useEffect(() => {
    if (blankModalOpen) setBlankIdKey(crypto.randomUUID());
  }, [blankModalOpen]);

  const canWrite = can('billing:write');

  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [jobsRes, custRes, contRes] = await Promise.all([
        opsApi.jobs.list({ status: 'trip_closed', billable: true, page_size: 250 } as any, signal),
        masterdataApi.customers.list({ page_size: 250 }),
        masterdataApi.contracts.list({ page_size: 250 }),
      ]);
      const jobItems = jobsRes.results || [];
      const custItems = Array.isArray(custRes) ? custRes : (custRes as { results?: Customer[] }).results || [];
      const contItems = (Array.isArray(contRes) ? contRes : (contRes as { results?: Contract[] }).results || []).filter(
        (c) => c.status === 'active'
      );
      setJobs(jobItems);
      setCustomers(custItems);
      setContracts(contItems);
    } catch (err) {
      if ((err as Error)?.name !== 'AbortError') {
        toast({
          type: 'error',
          title: 'Failed to load billing queue',
          description: getErrorMessage(err, 'Could not retrieve closed jobs.'),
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

  // Auto-refresh: 45s interval, pause if any creation modal is open, trigger on window focus
  useAutoRefresh({
    onRefresh: () => loadData(),
    intervalMs: 45000,
    isPaused: fromJobsModalOpen || monthlyModalOpen || rentalModalOpen || blankModalOpen || submitting,
  });

  const customerMap = useMemo(() => new Map(customers.map((c) => [c.id, c.name])), [customers]);

  // Filtered jobs list: only billable jobs (charges > 0, not yet invoiced, eligible status)
  const filteredJobs = useMemo(() => {
    return jobs.filter((j) => {
      const charges = parseFloat(j.total_charges) || 0;
      if (charges <= 0) return false;
      if (j.status !== 'trip_closed') return false;
      if ((j as any).invoiced || (j as any).invoice_id) return false;

      if (customerFilter && j.customer !== customerFilter) return false;
      if (branchFilter && j.branch !== branchFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const jNo = j.job_no?.toLowerCase() || '';
        const cName = (customerMap.get(j.customer) || j.customer_name || '').toLowerCase();
        if (!jNo.includes(q) && !cName.includes(q)) return false;
      }
      return true;
    });
  }, [jobs, customerFilter, branchFilter, search, customerMap]);

  // Group filtered jobs by Customer
  const jobsByCustomer = useMemo(() => {
    const map = new Map<string, { customerId: string; customerName: string; branchId: string; jobs: Job[] }>();
    for (const job of filteredJobs) {
      const cId = job.customer;
      const cName = customerMap.get(cId) || job.customer_name || 'Customer';
      const existing = map.get(cId);
      if (existing) {
        existing.jobs.push(job);
      } else {
        map.set(cId, {
          customerId: cId,
          customerName: cName,
          branchId: job.branch,
          jobs: [job],
        });
      }
    }
    return Array.from(map.values());
  }, [filteredJobs, customerMap]);

  // Summary counts (Rule 8)
  const totalUnbilledJobs = filteredJobs.length;
  const totalUnbilledValue = useMemo(
    () => filteredJobs.reduce((sum, j) => sum + (parseFloat(j.total_charges) || 0), 0),
    [filteredJobs],
  );
  const selectedJobs = useMemo(
    () => jobs.filter((j) => selectedJobIds.has(j.id)),
    [jobs, selectedJobIds],
  );
  const selectedValue = useMemo(
    () => selectedJobs.reduce((sum, j) => sum + (parseFloat(j.total_charges) || 0), 0),
    [selectedJobs],
  );

  // Checkbox selection helpers
  const toggleJobSelect = (job: Job) => {
    setSelectedJobIds((prev) => {
      const next = new Set(prev);
      if (next.has(job.id)) {
        next.delete(job.id);
      } else {
        // Verify customer & branch compatibility
        if (selectedJobs.length > 0) {
          const first = selectedJobs[0];
          if (first.customer !== job.customer) {
            toast({
              type: 'error',
              title: 'Customer Mismatch',
              description: 'All jobs in an invoice must belong to the same customer.',
            });
            return prev;
          }
          if (first.branch !== job.branch) {
            toast({
              type: 'error',
              title: 'Branch Mismatch',
              description: 'All jobs in an invoice must belong to the same branch.',
            });
            return prev;
          }
        }
        next.add(job.id);
      }
      return next;
    });
  };

  const selectAllCustomerJobs = (cJobs: Job[]) => {
    if (cJobs.length === 0) return;
    const allSelected = cJobs.every((j) => selectedJobIds.has(j.id));
    if (allSelected) {
      setSelectedJobIds((prev) => {
        const next = new Set(prev);
        cJobs.forEach((j) => next.delete(j.id));
        return next;
      });
    } else {
      setSelectedJobIds(new Set(cJobs.map((j) => j.id)));
    }
  };

  // Submit invoice from selected jobs
  const handleCreateFromJobs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedJobs.length === 0) return;
    const customerId = selectedJobs[0].customer;

    setSubmitting(true);
    try {
      const invoice = await billingApi.invoices.createFromJobs({
        customer_id: customerId,
        job_ids: Array.from(selectedJobIds),
        invoice_date: fromJobsInvoiceDate,
        billing_basis: fromJobsBasis,
      }, { 'Idempotency-Key': fromJobsIdKey });
      setFromJobsIdKey(crypto.randomUUID());
      toast({
        type: 'success',
        title: 'Invoice Generated',
        description: `Invoice ${invoice.invoice_no} created from ${selectedJobIds.size} closed jobs.`,
      });
      setFromJobsModalOpen(false);
      setSelectedJobIds(new Set());
      navigate(`/app/finance/invoices/${invoice.id}`);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to create invoice',
        description: getErrorMessage(err, 'Could not generate invoice from selected jobs.'),
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Monthly invoices run
  const handleMonthlyRun = async (e: React.FormEvent) => {
    e.preventDefault();
    const companyId = user?.companies?.[0]?.id;
    if (!companyId) {
      toast({ type: 'error', title: 'Company required' });
      return;
    }
    if (!monthlyPeriodFrom || !monthlyPeriodTo) {
      toast({ type: 'error', title: 'Period dates required' });
      return;
    }

    setSubmitting(true);
    try {
      const result = await billingApi.invoices.createMonthly({
        company_id: companyId,
        period_from: monthlyPeriodFrom,
        period_to: monthlyPeriodTo,
        invoice_date: monthlyInvoiceDate || undefined,
      }, { 'Idempotency-Key': monthlyIdKey });
      setMonthlyIdKey(crypto.randomUUID());
      const count = Array.isArray(result) ? result.length : 1;
      toast({
        type: 'success',
        title: 'Monthly Invoices Generated',
        description: `Successfully executed monthly run: ${count} invoices created.`,
      });
      setMonthlyModalOpen(false);
      navigate('/app/finance/invoices');
    } catch (err) {
      toast({
        type: 'error',
        title: 'Monthly Run Failed',
        description: getErrorMessage(err, 'Could not execute monthly billing run.'),
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Rental invoice
  const handleRentalRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rentalContractId) {
      toast({ type: 'error', title: 'Rental contract required' });
      return;
    }
    if (!rentalPeriodFrom || !rentalPeriodTo) {
      toast({ type: 'error', title: 'Period dates required' });
      return;
    }

    setSubmitting(true);
    try {
      const invoice = await billingApi.invoices.createRental({
        contract_id: rentalContractId,
        period_from: rentalPeriodFrom,
        period_to: rentalPeriodTo,
        branch_id: rentalBranchId || undefined,
        invoice_date: rentalInvoiceDate || undefined,
      }, { 'Idempotency-Key': rentalIdKey });
      setRentalIdKey(crypto.randomUUID());
      toast({
        type: 'success',
        title: 'Rental Invoice Created',
        description: `Rental invoice ${invoice.invoice_no} generated successfully.`,
      });
      setRentalModalOpen(false);
      navigate(`/app/finance/invoices/${invoice.id}`);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Rental Generation Failed',
        description: getErrorMessage(err, 'Could not generate rental invoice.'),
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Blank invoice
  const handleBlankInvoice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!blankCustomerId) {
      toast({ type: 'error', title: 'Customer required' });
      return;
    }
    if (!blankBranchId) {
      toast({ type: 'error', title: 'Branch required' });
      return;
    }

    setSubmitting(true);
    try {
      const invoice = await billingApi.invoices.createBlank({
        customer_id: blankCustomerId,
        branch_id: blankBranchId,
        billing_basis: blankBasis,
        invoice_date: blankInvoiceDate || undefined,
        contract_id: blankContractId || null,
      }, { 'Idempotency-Key': blankIdKey });
      setBlankIdKey(crypto.randomUUID());
      toast({
        type: 'success',
        title: 'Blank Invoice Created',
        description: `Draft invoice ${invoice.invoice_no} initialized.`,
      });
      setBlankModalOpen(false);
      navigate(`/app/finance/invoices/${invoice.id}`);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Creation Failed',
        description: getErrorMessage(err, 'Could not create blank invoice.'),
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Billing Work Queue"
        description="Select closed operational jobs to create customer invoices, run monthly billing batches, or bill rental contracts."
        breadcrumbs={[{ label: 'Finance' }, { label: 'Billing' }]}
        actions={
          canWrite && (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                icon={Calendar}
                onClick={() => setMonthlyModalOpen(true)}
              >
                Monthly Run
              </Button>
              <Button
                variant="secondary"
                size="sm"
                icon={Building}
                onClick={() => setRentalModalOpen(true)}
              >
                Rental Invoice
              </Button>
              <Button
                variant="secondary"
                size="sm"
                icon={Plus}
                onClick={() => setBlankModalOpen(true)}
              >
                Blank Invoice
              </Button>
              <Button
                variant="primary"
                size="sm"
                icon={FileText}
                disabled={selectedJobIds.size === 0}
                onClick={() => setFromJobsModalOpen(true)}
              >
                Create Invoice ({selectedJobIds.size})
              </Button>
            </div>
          )
        }
      />

      {/* KPI Highlights Bar */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Unbilled Jobs</span>
          <span className="text-lg font-bold text-slate-900 font-mono mt-0.5 block">
            {totalUnbilledJobs} jobs
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Unbilled Charges Value</span>
          <span className="text-lg font-bold text-brand-900 font-mono mt-0.5 block">
            {formatCurrency(totalUnbilledValue)}
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Customers Pending Billing</span>
          <span className="text-lg font-bold text-slate-800 font-mono mt-0.5 block">
            {jobsByCustomer.length} accounts
          </span>
        </div>
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-xs">
          <span className="text-xs text-slate-400 font-medium block">Selected for Invoicing</span>
          <span className="text-lg font-bold text-emerald-700 font-mono mt-0.5 block">
            {selectedJobIds.size} ({formatCurrency(selectedValue)})
          </span>
        </div>
      </div>

      {/* Filters Toolbar */}
      <Toolbar className="flex-wrap gap-3">
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search job # or customer..."
          className="w-full sm:w-64"
        />

        <Select
          className="w-56"
          value={customerFilter}
          onChange={(e) => setCustomerFilter(e.target.value)}
          options={[
            { label: 'All Customers', value: '' },
            ...customers.map((c) => ({ label: c.name, value: c.id })),
          ]}
        />

        <Select
          className="w-48"
          value={branchFilter}
          onChange={(e) => setBranchFilter(e.target.value)}
          options={[
            { label: 'All Branches', value: '' },
            ...branches.map((b) => ({ label: b.name, value: b.id })),
          ]}
        />

        <div className="ml-auto flex items-center gap-2">
          <Link
            to="/app/finance/invoices"
            className="text-xs font-semibold text-brand-700 hover:underline flex items-center gap-1"
          >
            View All Invoices <ArrowRight size={14} />
          </Link>
        </div>
      </Toolbar>

      {/* Customer Groups Work Queue */}
      {loading ? (
        <div className="py-12 text-center text-slate-400">
          <div className="inline-block h-8 w-8 animate-spin rounded-full border-4 border-brand-500 border-t-transparent" />
          <p className="mt-2 text-sm">Loading closed jobs work queue...</p>
        </div>
      ) : jobsByCustomer.length === 0 ? (
        <Card className="p-12 text-center text-slate-400">
          <CheckSquare size={36} className="mx-auto text-slate-300 mb-2" />
          <h4 className="text-sm font-semibold text-slate-700">All Closed Jobs Invoiced</h4>
          <p className="text-xs text-slate-500 mt-1">
            There are no trip-closed jobs currently awaiting invoice generation.
          </p>
        </Card>
      ) : (
        <div className="space-y-5">
          {jobsByCustomer.map((group) => {
            const groupSelectedCount = group.jobs.filter((j) => selectedJobIds.has(j.id)).length;
            const allGroupSelected = groupSelectedCount === group.jobs.length && group.jobs.length > 0;
            const groupTotalValue = group.jobs.reduce(
              (sum, j) => sum + (parseFloat(j.total_charges) || 0),
              0,
            );

            return (
              <Card key={group.customerId} className="p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between border-b border-slate-100 pb-3 gap-2">
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => selectAllCustomerJobs(group.jobs)}
                      className="text-slate-400 hover:text-brand-600"
                    >
                      {allGroupSelected ? (
                        <CheckSquare size={18} className="text-brand-600" />
                      ) : (
                        <Square size={18} />
                      )}
                    </button>
                    <div>
                      <Link
                        to={`/app/customers/${group.customerId}`}
                        className="font-semibold text-sm text-slate-900 hover:underline hover:text-brand-600 flex items-center gap-1.5"
                      >
                        {group.customerName}
                        <ExternalLink size={12} className="text-slate-400" />
                      </Link>
                      <span className="text-xs text-slate-400">
                        {group.jobs.length} unbilled jobs · Total: {formatCurrency(groupTotalValue)}
                      </span>
                    </div>
                  </div>

                  {canWrite && groupSelectedCount > 0 && (
                    <Button
                      variant="primary"
                      size="xs"
                      onClick={() => setFromJobsModalOpen(true)}
                    >
                      Create Invoice ({groupSelectedCount} jobs)
                    </Button>
                  )}
                </div>

                <div className="divide-y divide-slate-100">
                  {group.jobs.map((job) => {
                    const isSelected = selectedJobIds.has(job.id);
                    return (
                      <div
                        key={job.id}
                        className={`flex flex-wrap items-center justify-between py-2.5 px-2 rounded-md transition-colors ${
                          isSelected ? 'bg-brand-50/50' : 'hover:bg-slate-50'
                        }`}
                      >
                        <div className="flex items-center gap-3">
                          <button
                            onClick={() => toggleJobSelect(job)}
                            className="text-slate-400 hover:text-brand-600"
                          >
                            {isSelected ? (
                              <CheckSquare size={16} className="text-brand-600" />
                            ) : (
                              <Square size={16} />
                            )}
                          </button>
                          <div>
                            <Link
                              to="/app/jobs"
                              className="font-mono text-xs font-semibold text-brand-800 hover:underline block"
                            >
                              {job.job_no}
                            </Link>
                            <span className="text-[11px] text-slate-500">
                              {job.pickup_location_name} → {job.delivery_location_name}
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center gap-4 text-xs">
                          <Badge tone="info">Trip Closed</Badge>
                          <span className="font-mono font-bold text-slate-900">
                            {formatCurrency(job.total_charges)}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Modal: Create Invoice from Selected Jobs */}
      <Modal
        open={fromJobsModalOpen}
        onClose={() => setFromJobsModalOpen(false)}
        title="Generate Invoice from Jobs"
        subtitle={`Generate a consolidated invoice for ${selectedJobs.length} selected job(s).`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setFromJobsModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateFromJobs} loading={submitting}>
              Generate Invoice
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateFromJobs} className="space-y-4">
          <div className="rounded-lg bg-slate-50 p-3 text-xs space-y-1">
            <div className="flex justify-between">
              <span className="text-slate-500">Customer:</span>
              <span className="font-semibold text-slate-800">
                {selectedJobs[0]?.customer_name || customerMap.get(selectedJobs[0]?.customer)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Total Unbilled Amount:</span>
              <span className="font-mono font-bold text-brand-900">{formatCurrency(selectedValue)}</span>
            </div>
          </div>

          <Field label="Invoice Date" required>
            <Input
              type="date"
              value={fromJobsInvoiceDate}
              onChange={(e) => setFromJobsInvoiceDate(e.target.value)}
            />
          </Field>

          <Field label="Billing Basis">
            <Select
              value={fromJobsBasis}
              onChange={(e) => setFromJobsBasis(e.target.value as 'job' | 'trip')}
              options={[
                { label: 'Per Job Basis', value: 'job' },
                { label: 'Per Trip Basis', value: 'trip' },
              ]}
            />
          </Field>
        </form>
      </Modal>

      {/* Modal: Monthly Invoices Run */}
      <Modal
        open={monthlyModalOpen}
        onClose={() => setMonthlyModalOpen(false)}
        title="Execute Monthly Invoices Run"
        subtitle="Generate monthly consolidated invoices for contracts across the organization."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setMonthlyModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleMonthlyRun} loading={submitting}>
              Run Monthly Batch
            </Button>
          </div>
        }
      >
        <form onSubmit={handleMonthlyRun} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Period From" required>
              <Input
                type="date"
                value={monthlyPeriodFrom}
                onChange={(e) => setMonthlyPeriodFrom(e.target.value)}
              />
            </Field>

            <Field label="Period To" required>
              <Input
                type="date"
                value={monthlyPeriodTo}
                onChange={(e) => setMonthlyPeriodTo(e.target.value)}
              />
            </Field>
          </div>

          <Field label="Invoice Date" required>
            <Input
              type="date"
              value={monthlyInvoiceDate}
              onChange={(e) => setMonthlyInvoiceDate(e.target.value)}
            />
          </Field>
        </form>
      </Modal>

      {/* Modal: Rental Invoice */}
      <Modal
        open={rentalModalOpen}
        onClose={() => setRentalModalOpen(false)}
        title="Generate Rental Invoice"
        subtitle="Bill vehicle or equipment rental contract for a designated period."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRentalModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleRentalRun} loading={submitting}>
              Generate Rental Invoice
            </Button>
          </div>
        }
      >
        <form onSubmit={handleRentalRun} className="space-y-4">
          <Field label="Rental Contract" required>
            <Select
              emptyHint={{ entityName: 'Contracts', createHref: '/app/admin/settings', hasPermission: can('billing:write') }}
              value={rentalContractId}
              onChange={(e) => setRentalContractId(e.target.value)}
              options={[
                { label: 'Select Rental Contract', value: '' },
                ...contracts
                  .filter((c) => c.contract_type === 'rental')
                  .map((c) => ({
                    label: `${c.contract_no} — ${c.customer_name || 'Customer'}`,
                    value: c.id,
                  })),
              ]}
            />
          </Field>

          <Field label="Branch">
            <Select
              value={rentalBranchId}
              onChange={(e) => setRentalBranchId(e.target.value)}
              options={[
                { label: 'Default Customer Branch', value: '' },
                ...branches.map((b) => ({ label: b.name, value: b.id })),
              ]}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Period From" required>
              <Input
                type="date"
                value={rentalPeriodFrom}
                onChange={(e) => setRentalPeriodFrom(e.target.value)}
              />
            </Field>

            <Field label="Period To" required>
              <Input
                type="date"
                value={rentalPeriodTo}
                onChange={(e) => setRentalPeriodTo(e.target.value)}
              />
            </Field>
          </div>

          <Field label="Invoice Date" required>
            <Input
              type="date"
              value={rentalInvoiceDate}
              onChange={(e) => setRentalInvoiceDate(e.target.value)}
            />
          </Field>
        </form>
      </Modal>

      {/* Modal: Blank Invoice */}
      <Modal
        open={blankModalOpen}
        onClose={() => setBlankModalOpen(false)}
        title="Create Blank Invoice"
        subtitle="Initialize a new draft invoice with manual line items."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setBlankModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleBlankInvoice} loading={submitting}>
              Create Invoice
            </Button>
          </div>
        }
      >
        <form onSubmit={handleBlankInvoice} className="space-y-4">
          <Field label="Customer" required>
            <Select
              value={blankCustomerId}
              onChange={(e) => setBlankCustomerId(e.target.value)}
              options={[
                { label: 'Select Customer', value: '' },
                ...customers.map((c) => ({ label: c.name, value: c.id })),
              ]}
              emptyHint={{ entityName: 'Customers', createHref: '/app/customers', hasPermission: can('customers:create') || can('customers:write') }}
            />
          </Field>

          <Field label="Branch" required>
            <Select
              value={blankBranchId}
              onChange={(e) => setBlankBranchId(e.target.value)}
              options={[
                { label: 'Select Branch', value: '' },
                ...branches.map((b) => ({ label: b.name, value: b.id })),
              ]}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Billing Basis">
              <Select
                value={blankBasis}
                onChange={(e) => setBlankBasis(e.target.value as BillingBasis)}
                options={[
                  { label: 'Job Basis', value: 'job' },
                  { label: 'Trip Basis', value: 'trip' },
                  { label: 'Monthly Rental', value: 'monthly_rental' },
                  { label: 'Contract Fixed', value: 'contract_fixed' },
                ]}
              />
            </Field>

            <Field label="Invoice Date" required>
              <Input
                type="date"
                value={blankInvoiceDate}
                onChange={(e) => setBlankInvoiceDate(e.target.value)}
              />
            </Field>
          </div>

          <Field label="Contract (Optional)">
            <Select
              value={blankContractId}
              onChange={(e) => setBlankContractId(e.target.value)}
              options={[
                { label: 'No Specific Contract', value: '' },
                ...contracts.map((c) => ({ label: `${c.contract_no} (${c.contract_type})`, value: c.id })),
              ]}
            />
          </Field>
        </form>
      </Modal>
    </div>
  );
}
export default BillingPage;
