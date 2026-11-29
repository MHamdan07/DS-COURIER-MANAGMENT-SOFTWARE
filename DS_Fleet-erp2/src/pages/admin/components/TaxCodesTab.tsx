import { useEffect, useState, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Edit2, Lock, FileText, ExternalLink } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDate, formatCurrency, getCompanyToday } from '@/lib/utils';
import { adminApi, extractResults, type TaxCode, type TaxCodeInvoiceItem } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

interface TaxCodesTabProps {
  readOnly?: boolean;
}

export function TaxCodesTab({ readOnly = false }: TaxCodesTabProps) {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const [taxCodes, setTaxCodes] = useState<TaxCode[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal: Add / Edit Tax Code
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCode, setEditingCode] = useState<TaxCode | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [taxAuthority, setTaxAuthority] = useState('');
  const [ratePercent, setRatePercent] = useState('15.00');
  const [validFrom, setValidFrom] = useState('');
  const [validTo, setValidTo] = useState('');
  const [status, setStatus] = useState('active');
  const [submitting, setSubmitting] = useState(false);

  // Modal: View Invoices Using Code
  const [invoicesModalOpen, setInvoicesModalOpen] = useState(false);
  const [selectedTaxCode, setSelectedTaxCode] = useState<TaxCode | null>(null);
  const [invoicesLoading, setInvoicesLoading] = useState(false);
  const [codeInvoices, setCodeInvoices] = useState<TaxCodeInvoiceItem[]>([]);

  const canManageTax = !readOnly && (can('tax:manage') || can('platform:write'));

  const loadData = () => {
    setLoading(true);
    adminApi.taxCodes
      .list()
      .then((res) => setTaxCodes(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingCode(null);
    setCode('');
    setName('');
    setTaxAuthority('');
    setRatePercent('15.00');
    setValidFrom(getCompanyToday());
    setValidTo('');
    setStatus('active');
    setModalOpen(true);
  };

  const openEdit = (t: TaxCode) => {
    setEditingCode(t);
    setCode(t.code);
    setName(t.name);
    setTaxAuthority(t.tax_authority || '');
    setRatePercent(String(t.rate_percent));
    setValidFrom(t.valid_from || '');
    setValidTo(t.valid_to || '');
    setStatus(t.status);
    setModalOpen(true);
  };

  const openViewInvoices = (t: TaxCode) => {
    setSelectedTaxCode(t);
    setInvoicesModalOpen(true);
    setInvoicesLoading(true);
    adminApi.taxCodes
      .invoices(t.id)
      .then((res) => setCodeInvoices(Array.isArray(res) ? res : []))
      .catch(() => setCodeInvoices([]))
      .finally(() => setInvoicesLoading(false));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const parsedRate = parseFloat(ratePercent);
    if (isNaN(parsedRate) || parsedRate < 0 || parsedRate > 100) {
      toast({
        type: 'error',
        title: 'Validation Error',
        description: 'Rate percentage must be between 0 and 100%.',
      });
      return;
    }

    setSubmitting(true);

    const payload = {
      company: editingCode?.company || currentCompany?.id,
      code: code.trim(),
      name: name.trim(),
      tax_authority: taxAuthority.trim(),
      rate_percent: ratePercent,
      valid_from: validFrom || null,
      valid_to: validTo || null,
      status,
    };

    try {
      if (editingCode) {
        await adminApi.taxCodes.update(editingCode.id, payload);
        toast({ type: 'success', title: 'Sales tax code updated', description: `${code} updated.` });
      } else {
        await adminApi.taxCodes.create(payload);
        toast({ type: 'success', title: 'Sales tax code created', description: `${code} created.` });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Could not save sales tax code.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return taxCodes;
    const q = search.toLowerCase();
    return taxCodes.filter(
      (t) =>
        t.code.toLowerCase().includes(q) ||
        t.name.toLowerCase().includes(q) ||
        (t.tax_authority && t.tax_authority.toLowerCase().includes(q))
    );
  }, [taxCodes, search]);

  const columns: Column<TaxCode>[] = [
    {
      key: 'code',
      header: 'Tax Code',
      render: (t) => (
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <button
            type="button"
            onClick={() => openViewInvoices(t)}
            className="font-mono text-xs font-semibold text-brand-700 hover:text-brand-900 hover:underline flex items-center gap-1 text-left whitespace-nowrap"
            title="Click to view invoices that used this tax code"
          >
            {t.code}
          </button>
          {t.is_locked && (
            <span title="Used on posted invoices — rate is locked">
              <Lock size={12} className="text-amber-600 shrink-0" />
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'name',
      header: 'Description',
      render: (t) => <span className="font-medium text-slate-900 whitespace-nowrap">{t.name}</span>,
    },
    {
      key: 'tax_authority',
      header: 'Authority',
      render: (t) => (
        <span className="text-xs font-medium text-slate-600 whitespace-nowrap">
          {t.tax_authority || '—'}
        </span>
      ),
    },
    {
      key: 'rate',
      header: 'Rate (%)',
      render: (t) => (
        <span className="font-semibold text-emerald-700 whitespace-nowrap">
          {Number(t.rate_percent).toFixed(2)}%
        </span>
      ),
    },
    {
      key: 'validity',
      header: 'Validity Period',
      render: (t) => (
        <span className="text-xs text-slate-500 whitespace-nowrap">
          {t.valid_from ? formatDate(t.valid_from) : 'Evergreen'}
          {t.valid_to ? ` to ${formatDate(t.valid_to)}` : ' onwards'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (t) => (
        <span className="whitespace-nowrap">
          <StatusBadge status={t.status} />
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (t) => (
        <div className="flex items-center justify-end gap-1 whitespace-nowrap">
          <Button
            variant="ghost"
            size="xs"
            icon={FileText}
            onClick={() => openViewInvoices(t)}
            title="View invoices that used this code"
          >
            Invoices
          </Button>
          {canManageTax && (
            <Button variant="ghost" size="xs" icon={Edit2} onClick={() => openEdit(t)}>
              Edit
            </Button>
          )}
        </div>
      ),
    },
  ];

  const invoiceColumns: Column<TaxCodeInvoiceItem>[] = [
    {
      key: 'invoice_no',
      header: 'Invoice #',
      render: (item) => (
        <Link
          to={`/app/finance/invoices/${item.invoice_id}`}
          className="font-mono text-xs font-semibold text-brand-700 hover:underline flex items-center gap-1"
        >
          {item.invoice_no} <ExternalLink size={10} />
        </Link>
      ),
    },
    {
      key: 'invoice_date',
      header: 'Date',
      render: (item) => <span className="text-xs text-slate-600">{item.invoice_date ? formatDate(item.invoice_date) : '—'}</span>,
    },
    {
      key: 'customer_name',
      header: 'Customer',
      render: (item) => <span className="text-xs font-medium text-slate-900">{item.customer_name}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (item) => <StatusBadge status={item.status} />,
    },
    {
      key: 'line_description',
      header: 'Line Item',
      render: (item) => <span className="text-xs text-slate-700 block truncate max-w-[180px]" title={item.line_description}>{item.line_description}</span>,
    },
    {
      key: 'taxable_amount',
      header: 'Taxable Amt',
      align: 'right',
      render: (item) => <span className="font-mono text-xs">{formatCurrency(item.taxable_amount)}</span>,
    },
    {
      key: 'tax_rate',
      header: 'Rate',
      align: 'right',
      render: (item) => <span className="font-mono text-xs text-slate-600">{Number(item.tax_rate).toFixed(1)}%</span>,
    },
    {
      key: 'tax_amount',
      header: 'Sales Tax',
      align: 'right',
      render: (item) => <span className="font-mono text-xs font-medium text-emerald-700">{formatCurrency(item.tax_amount)}</span>,
    },
    {
      key: 'line_total',
      header: 'Total',
      align: 'right',
      render: (item) => <span className="font-mono text-xs font-bold text-slate-900">{formatCurrency(item.line_total)}</span>,
    },
  ];

  const isEditingLocked = Boolean(editingCode?.is_locked);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Sales Tax Codes</h3>
          <p className="text-xs text-slate-500">Manage indirect sales tax rates applied on billing invoices and service lines.</p>
        </div>
        {canManageTax && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Sales Tax Code
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search tax code, name, authority..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} tax codes</span>
      </Toolbar>

      <div className="overflow-x-auto min-w-full">
        <DataTable columns={columns} data={filtered} keyField={(t) => t.id} pageSize={10} loading={loading} />
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingCode ? 'Edit Sales Tax Code' : 'Add Sales Tax Code'}
        subtitle="Configure tax classification rate and jurisdiction authority"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field
            label="Tax Code"
            required
            hint={isEditingLocked ? 'Used on posted invoices — code cannot be changed' : undefined}
          >
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="e.g. PRA15 or ST-STD"
              required
              disabled={isEditingLocked}
            />
          </Field>

          <Field label="Tax Name / Description" required>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. PRA Freight 15%"
              required
            />
          </Field>

          <Field label="Tax Authority (optional)" hint="e.g. PRA, SRB, FBR, KPRA, BRA">
            <Input
              value={taxAuthority}
              onChange={(e) => setTaxAuthority(e.target.value)}
              placeholder="e.g. PRA"
            />
          </Field>

          <Field
            label="Rate Percentage (%)"
            required
            hint={
              isEditingLocked
                ? 'Used on posted invoices — create a new code to change the rate'
                : 'Rate percentage (0 – 100)'
            }
          >
            <Input
              type="number"
              step="0.01"
              min="0"
              max="100"
              value={ratePercent}
              onChange={(e) => setRatePercent(e.target.value)}
              required
              disabled={isEditingLocked}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Valid From" required>
              <Input
                type="date"
                value={validFrom}
                onChange={(e) => setValidFrom(e.target.value)}
                required
              />
            </Field>

            <Field label="Valid To (optional)">
              <Input
                type="date"
                value={validTo}
                onChange={(e) => setValidTo(e.target.value)}
              />
            </Field>
          </div>

          <Field label="Status" required>
            <Select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              options={[
                { label: 'Active', value: 'active' },
                { label: 'Inactive', value: 'inactive' },
              ]}
            />
          </Field>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" type="button" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" loading={submitting}>
              {editingCode ? 'Save Changes' : 'Create Sales Tax Code'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: View Invoices Using Code */}
      <Modal
        open={invoicesModalOpen}
        onClose={() => setInvoicesModalOpen(false)}
        title={`Invoices Using ${selectedTaxCode?.name || selectedTaxCode?.code || 'Sales Tax Code'}`}
        subtitle={`Code: ${selectedTaxCode?.code || '—'} · Rate: ${selectedTaxCode?.rate_percent || '0'}% · Authority: ${selectedTaxCode?.tax_authority || '—'}`}
        size="xl"
      >
        <div className="space-y-4">
          <DataTable
            columns={invoiceColumns}
            data={codeInvoices}
            keyField={(item) => item.line_id}
            loading={invoicesLoading}
            emptyTitle="No invoices found"
            emptyDescription="No invoice lines have used this sales tax code yet."
          />
          <div className="flex justify-end pt-4 border-t border-slate-100">
            <Button variant="secondary" onClick={() => setInvoicesModalOpen(false)}>
              Close
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

