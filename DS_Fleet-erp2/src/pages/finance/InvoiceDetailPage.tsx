import { useCallback, useEffect, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  ArrowLeft,
  XCircle,
  Plus,
  Send,
  User,
  ExternalLink,
  Percent,
  AlertTriangle,
  Printer,
  Edit2,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusBadge, Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useSettings } from '@/lib/settings';
import { formatCurrency, formatDate, getCompanyToday } from '@/lib/format';
import { getErrorMessage } from '@/lib/errorUtils';
import { api } from '@/lib/apiClient';
import type { components } from '@/lib/api-types';
import {
  billingApi,
  type Invoice,
  type InvoiceLine,
  type CreditDebitNote,
  type ChargeType,
  type NoteType,
} from '@/lib/billingApi';
import { financeApi } from '@/lib/financeApi';
import { masterdataApi, type Customer } from '@/lib/masterdataApi';

export type TaxCode = components['schemas']['TaxCode'];

const CHARGE_TYPE_OPTIONS: { label: string; value: ChargeType }[] = [
  { label: 'Freight', value: 'freight' },
  { label: 'Parking', value: 'parking' },
  { label: 'Rental', value: 'rental' },
  { label: 'Other', value: 'other' },
];

export function InvoiceDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { can, currentCompany } = useAuth();
  const { currency: currencyCode } = useSettings();
  const toast = useToast();

  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [taxCodes, setTaxCodes] = useState<TaxCode[]>([]);
  const [balance, setBalance] = useState<string | null>(null);
  const [notes, setNotes] = useState<CreditDebitNote[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);

  // Add line item modal state
  const [addLineModalOpen, setAddLineModalOpen] = useState(false);
  const [lineDesc, setLineDesc] = useState('');
  const [lineQty, setLineQty] = useState('1');
  const [lineRate, setLineRate] = useState('');
  const [lineChargeType, setLineChargeType] = useState<ChargeType>('freight');
  const [lineOtherLabel, setLineOtherLabel] = useState('');
  const [lineTaxCodeId, setLineTaxCodeId] = useState('');
  const [lineDiscount, setLineDiscount] = useState('0');
  const [lineErrors, setLineErrors] = useState<Record<string, string>>({});

  // Set line discount modal state
  const [discountModalOpen, setDiscountModalOpen] = useState(false);
  const [selectedLineId, setSelectedLineId] = useState<string | null>(null);
  const [discountValue, setDiscountValue] = useState('');

  // Create credit/debit note modal state
  const [noteModalOpen, setNoteModalOpen] = useState(false);
  const [noteType, setNoteType] = useState<NoteType>('credit');
  const [noteAmount, setNoteAmount] = useState('');
  const [noteReason, setNoteReason] = useState('');
  const [noteTaxAmount, setNoteTaxAmount] = useState('');
  const [noteErrors, setNoteErrors] = useState<Record<string, string>>({});

  // Customer PO reference edit state
  const [editingPo, setEditingPo] = useState(false);
  const [poInput, setPoInput] = useState('');
  const [poSaving, setPoSaving] = useState(false);
  const [retryingPosting, setRetryingPosting] = useState(false);

  const canWrite = can('billing:write');
  const canNotes = can('notes:write');

  const loadData = useCallback(async (signal?: AbortSignal) => {
    if (!id) return;
    setLoading(true);
    try {
      const invData = await billingApi.invoices.get(id, signal);
      setInvoice(invData);
      setPoInput(invData.customer_po_reference || '');

      // Load related customer
      if (invData.customer) {
        masterdataApi.customers.get(invData.customer)
          .then(setCustomer)
          .catch(() => {});
      }

      // Load live balance
      billingApi.invoices.balance(id)
        .then((res) => setBalance(res.balance))
        .catch(() => {});

      // Load notes
      billingApi.notes.list({ invoice: id }, signal)
        .then((res) => {
          const items = Array.isArray(res) ? res : res.results || [];
          setNotes(items.filter((n: any) => n.invoice === id || (n as any).invoice_id === id));
        })
        .catch(() => {});

      // Load tax codes
      api.get<TaxCode[] | { results?: TaxCode[] }>('/platform/tax-codes/')
        .then((res) => {
          const items = Array.isArray(res) ? res : res.results || [];
          setTaxCodes(items);
        })
        .catch(() => {});
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to load invoice',
        description: getErrorMessage(err, 'Unable to retrieve invoice record.'),
      });
    } finally {
      setLoading(false);
    }
  }, [id, toast]);

  useEffect(() => {
    const ctrl = new AbortController();
    loadData(ctrl.signal);
    return () => ctrl.abort();
  }, [loadData]);

  const handleSavePo = async () => {
    if (!invoice) return;
    setPoSaving(true);
    try {
      const updated = await billingApi.invoices.update(invoice.id, {
        customer_po_reference: poInput.trim() || null,
      });
      setInvoice((prev) => (prev ? { ...prev, customer_po_reference: updated.customer_po_reference } : updated));
      toast({ type: 'success', title: 'PO Reference Updated' });
      setEditingPo(false);
    } catch (err) {
      toast({ type: 'error', title: 'Failed to update PO', description: getErrorMessage(err) });
    } finally {
      setPoSaving(false);
    }
  };

  // Submit invoice
  const handleSubmitInvoice = async () => {
    if (!invoice || !canWrite) return;
    setActionBusy(true);
    try {
      const updated = await billingApi.invoices.submit(invoice.id);
      setInvoice(updated);
      toast({
        type: 'success',
        title: 'Invoice Submitted',
        description: `Invoice ${updated.invoice_no} has been processed successfully.`,
      });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Failed to submit invoice.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  // Cancel invoice
  const handleCancelInvoice = async () => {
    if (!invoice || !canWrite) return;
    if (!window.confirm(`Are you sure you want to cancel Invoice ${invoice.invoice_no}?`)) return;
    setActionBusy(true);
    try {
      const updated = await billingApi.invoices.cancel(invoice.id);
      setInvoice(updated);
      toast({
        type: 'success',
        title: 'Invoice Cancelled',
        description: `Invoice ${updated.invoice_no} is now cancelled.`,
      });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Cancellation Failed',
        description: getErrorMessage(err, 'Failed to cancel invoice.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  // Add line item
  const handleAddLineSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!invoice) return;
    const errors: Record<string, string> = {};
    if (!lineDesc.trim()) errors.description = 'Description is required';
    if (lineChargeType === 'other' && !lineOtherLabel.trim()) {
      errors.other_charge_label = 'Please specify the charge description';
    }
    const parsedQty = parseFloat(lineQty);
    if (isNaN(parsedQty) || parsedQty <= 0) errors.quantity = 'Quantity must be > 0';
    const parsedRate = parseFloat(lineRate);
    if (isNaN(parsedRate) || parsedRate < 0) errors.rate = 'Rate must be >= 0';

    if (Object.keys(errors).length > 0) {
      setLineErrors(errors);
      return;
    }

    setActionBusy(true);
    setLineErrors({});
    try {
      await billingApi.invoices.addLine(invoice.id, {
        description: lineDesc.trim(),
        quantity: parsedQty,
        rate: parsedRate,
        charge_type: lineChargeType,
        other_charge_label: lineChargeType === 'other' ? lineOtherLabel.trim() : null,
        tax_code_id: lineTaxCodeId || null,
        discount_amount: parseFloat(lineDiscount) || 0,
      });
      toast({ type: 'success', title: 'Line item added' });
      setAddLineModalOpen(false);
      setLineDesc('');
      setLineOtherLabel('');
      setLineQty('1');
      setLineRate('');
      setLineDiscount('0');
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not add line',
        description: getErrorMessage(err, 'Failed to add invoice line.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  // Set line discount
  const handleSetDiscountSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!invoice || !selectedLineId) return;
    const parsedDisc = parseFloat(discountValue);
    if (isNaN(parsedDisc) || parsedDisc < 0) {
      toast({ type: 'error', title: 'Invalid discount amount' });
      return;
    }

    setActionBusy(true);
    try {
      await billingApi.invoices.setDiscount(invoice.id, {
        line_id: selectedLineId,
        discount_amount: parsedDisc,
      });
      toast({ type: 'success', title: 'Discount updated' });
      setDiscountModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not update discount',
        description: getErrorMessage(err, 'Failed to set discount.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  // Create note
  const handleCreateNoteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!invoice) return;
    const errors: Record<string, string> = {};
    const parsedAmt = parseFloat(noteAmount);
    if (isNaN(parsedAmt) || parsedAmt <= 0) errors.amount = 'Amount must be > 0';
    if (!noteReason.trim()) errors.reason = 'Reason is required';

    if (Object.keys(errors).length > 0) {
      setNoteErrors(errors);
      return;
    }

    setActionBusy(true);
    setNoteErrors({});
    try {
      await billingApi.notes.create({
        invoice_id: invoice.id,
        note_type: noteType,
        amount: parsedAmt,
        reason: noteReason.trim(),
        tax_amount: noteTaxAmount ? parseFloat(noteTaxAmount) : null,
      });
      toast({ type: 'success', title: `${noteType === 'credit' ? 'Credit' : 'Debit'} note issued` });
      setNoteModalOpen(false);
      setNoteAmount('');
      setNoteReason('');
      setNoteTaxAmount('');
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not create note',
        description: getErrorMessage(err, 'Failed to create credit/debit note.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  // Submit note action
  const handleSubmitNote = async (noteId: string) => {
    setActionBusy(true);
    try {
      await billingApi.notes.submit(noteId);
      toast({ type: 'success', title: 'Note Submitted' });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Submission Failed',
        description: getErrorMessage(err, 'Could not submit note.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  // Cancel note action
  const handleCancelNote = async (noteId: string) => {
    if (!window.confirm('Cancel this note?')) return;
    setActionBusy(true);
    try {
      await billingApi.notes.cancel(noteId);
      toast({ type: 'success', title: 'Note Cancelled' });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Cancellation Failed',
        description: getErrorMessage(err, 'Could not cancel note.'),
      });
    } finally {
      setActionBusy(false);
    }
  };

  const handleRetryPosting = async () => {
    if (!invoice?.posting_id) return;
    setRetryingPosting(true);
    try {
      await financeApi.postings.retry(invoice.posting_id);
      toast({
        type: 'success',
        title: 'Posting Retried',
        description: 'Accounting entry has been regenerated successfully.',
      });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Posting Retry Failed',
        description: getErrorMessage(err, 'Failed to retry posting.'),
      });
    } finally {
      setRetryingPosting(false);
    }
  };

  const isDraft = invoice?.status === 'draft';

  const invDate = invoice?.invoice_date ? invoice.invoice_date.slice(0, 10) : getCompanyToday();
  const validTaxCodes = taxCodes.filter((tc) => {
    if (tc.status !== 'active') return false;
    if (tc.valid_from && tc.valid_from > invDate) return false;
    if (tc.valid_to && tc.valid_to < invDate) return false;
    return true;
  });

  const handleOpenAddLineModal = () => {
    const custDefaultTax = (customer as any)?.default_tax_code || '';
    setLineTaxCodeId(custDefaultTax);
    setAddLineModalOpen(true);
  };

  const lineColumns: Column<InvoiceLine>[] = [
    {
      key: 'description',
      header: 'Description',
      render: (l) => (
        <div>
          <span className="font-medium text-slate-900 block text-xs">{l.description}</span>
          <span className="text-[11px] text-slate-500 capitalize">
            {l.charge_type === 'other' ? (l.other_charge_label || 'Other') : l.charge_type.replace('_', ' ')}
          </span>
        </div>
      ),
    },
    {
      key: 'links',
      header: 'Linked Job / Trip & PO',
      render: (l) => (
        <div className="flex flex-col gap-0.5 text-[11px]">
          {l.job ? (
            <Link to="/app/jobs" className="text-brand-600 hover:underline flex items-center gap-1 font-mono">
              {l.job_no || 'Job'} <ExternalLink size={10} />
            </Link>
          ) : null}
          {l.trip ? (
            <Link to={`/app/trips/${l.trip}`} className="text-sky-600 hover:underline flex items-center gap-1 font-mono">
              {l.trip_no || 'Trip Sheet'} <ExternalLink size={10} />
            </Link>
          ) : null}
          {((l as any).job_po_reference || invoice?.customer_po_reference) && (
            <span className="text-[10px] text-slate-500 font-mono">
              PO: {(l as any).job_po_reference || invoice?.customer_po_reference}
            </span>
          )}
          {!l.job && !l.trip && !((l as any).job_po_reference || invoice?.customer_po_reference) && <span className="text-slate-400">—</span>}
        </div>
      ),
    },
    {
      key: 'quantity',
      header: 'Qty',
      align: 'right',
      render: (l) => <span className="font-mono text-xs">{Number(l.quantity).toFixed(2)}</span>,
    },
    {
      key: 'rate',
      header: 'Rate',
      align: 'right',
      render: (l) => <span className="font-mono text-xs">{formatCurrency(l.rate)}</span>,
    },
    {
      key: 'amount',
      header: 'Amount',
      align: 'right',
      render: (l) => <span className="font-mono text-xs font-medium">{formatCurrency(l.amount)}</span>,
    },
    {
      key: 'discount_amount',
      header: 'Discount',
      align: 'right',
      render: (l) => (
        <div className="flex items-center justify-end gap-1">
          <span className="font-mono text-xs text-rose-600">
            {parseFloat(l.discount_amount || '0') > 0 ? `-${formatCurrency(l.discount_amount)}` : '0.00'}
          </span>
          {isDraft && canWrite && (
            <button
              onClick={() => {
                setSelectedLineId(l.id);
                setDiscountValue(l.discount_amount ? String(l.discount_amount) : '0');
                setDiscountModalOpen(true);
              }}
              title="Set discount"
              className="text-slate-400 hover:text-brand-600 p-0.5"
            >
              <Percent size={12} />
            </button>
          )}
        </div>
      ),
    },
    {
      key: 'tax_amount',
      header: 'Sales Tax',
      align: 'right',
      render: (l) => {
        const rateVal = l.tax_rate != null ? Number(l.tax_rate) : null;
        const codeLabel = l.tax_code_name || l.tax_code_code;
        return (
          <div className="flex flex-col items-end">
            <span className="font-mono text-xs text-slate-600">{formatCurrency(l.tax_amount)}</span>
            {(codeLabel || rateVal != null) && (
              <span className="text-[10px] text-slate-400">
                {[codeLabel, rateVal != null ? `${rateVal.toFixed(1)}%` : null].filter(Boolean).join(' · ')}
              </span>
            )}
          </div>
        );
      },
    },

    {
      key: 'line_total',
      header: 'Total',
      align: 'right',
      render: (l) => <span className="font-mono text-xs font-bold text-slate-900">{formatCurrency(l.line_total)}</span>,
    },
  ];

  const noteColumns: Column<CreditDebitNote>[] = [
    {
      key: 'note_no',
      header: 'Note #',
      render: (n) => <span className="font-mono font-semibold text-xs text-slate-900">{n.note_no}</span>,
    },
    {
      key: 'note_type',
      header: 'Type',
      render: (n) => (
        <Badge tone={n.note_type === 'credit' ? 'warning' : 'neutral'}>
          {n.note_type.toUpperCase()} NOTE
        </Badge>
      ),
    },
    {
      key: 'reason',
      header: 'Reason',
      render: (n) => <span className="text-xs text-slate-700">{n.reason}</span>,
    },
    {
      key: 'amount',
      header: 'Base Amount',
      align: 'right',
      render: (n) => <span className="font-mono text-xs">{formatCurrency(n.amount)}</span>,
    },
    {
      key: 'tax_amount',
      header: 'Tax',
      align: 'right',
      render: (n) => <span className="font-mono text-xs text-slate-600">{formatCurrency(n.tax_amount || 0)}</span>,
    },
    {
      key: 'total_amount',
      header: 'Total',
      align: 'right',
      render: (n) => (
        <span className={`font-mono text-xs font-bold ${n.note_type === 'credit' ? 'text-rose-600' : 'text-slate-900'}`}>
          {n.note_type === 'credit' ? `-${formatCurrency(n.total_amount)}` : formatCurrency(n.total_amount)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (n) => <StatusBadge status={n.status} />,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (n) =>
        canNotes ? (
          <div className="flex items-center justify-end gap-1">
            {n.status === 'draft' && (
              <Button size="xs" variant="secondary" onClick={() => handleSubmitNote(n.id)} disabled={actionBusy}>
                Submit
              </Button>
            )}
            {n.status !== 'cancelled' && (
              <Button size="xs" variant="ghost" onClick={() => handleCancelNote(n.id)} disabled={actionBusy}>
                Cancel
              </Button>
            )}
          </div>
        ) : null,
    },
  ];

  if (loading) {
    return (
      <div className="space-y-4 py-8 text-center text-slate-400">
        <div className="inline-block h-8 w-8 animate-spin rounded-full border-4 border-brand-500 border-t-transparent" />
        <p className="text-sm">Loading invoice...</p>
      </div>
    );
  }

  if (!invoice) {
    return (
      <div className="py-12 text-center">
        <p className="text-slate-500">Invoice not found.</p>
        <Button variant="secondary" className="mt-4" onClick={() => navigate('/app/finance/invoices')}>
          Back to Invoices
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" icon={ArrowLeft} onClick={() => navigate('/app/finance/invoices')}>
          Back to Invoices
        </Button>
      </div>

      <PageHeader
        title={invoice.invoice_no}
        description={`Issued on ${formatDate(invoice.invoice_date, 'long')} · Due on ${formatDate(invoice.due_date, 'long')}`}
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              icon={Printer}
              onClick={() => window.print()}
            >
              Print Tax Invoice
            </Button>
            {isDraft && canWrite && (
              <>
                <Button
                  variant="primary"
                  size="sm"
                  icon={Send}
                  onClick={handleSubmitInvoice}
                  disabled={actionBusy || (invoice.lines?.length || 0) === 0}
                >
                  Submit Invoice
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={XCircle}
                  onClick={handleCancelInvoice}
                  disabled={actionBusy}
                  className="text-rose-600 hover:text-rose-700"
                >
                  Cancel
                </Button>
              </>
            )}
            {['approved', 'posted'].includes(invoice.status) && canNotes && (
              <Button
                variant="secondary"
                size="sm"
                icon={Plus}
                onClick={() => setNoteModalOpen(true)}
                disabled={actionBusy}
              >
                Issue Note
              </Button>
            )}
          </div>
        }
      />

      {/* Accounting entry posting failure banner */}
      {invoice.posting_status === 'failed' && (
        <div data-testid="posting-failure-banner" className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <AlertTriangle className="h-5 w-5 text-rose-600 shrink-0" />
            <span className="text-sm font-medium text-rose-800">
              Accounting entry failed: {invoice.posting_error || 'No active posting rule'}
            </span>
          </div>
          <Button
            size="sm"
            variant="secondary"
            className="border-rose-300 text-rose-800 hover:bg-rose-100"
            disabled={retryingPosting || !invoice.posting_id}
            onClick={handleRetryPosting}
          >
            {retryingPosting ? 'Retrying...' : 'Retry'}
          </Button>
        </div>
      )}

      {/* Control Flags */}
      {invoice.control_flags && invoice.control_flags.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {invoice.control_flags.map((flag) => (
            <Badge key={flag} tone="warning" className="font-semibold text-xs py-1 px-2.5">
              <AlertTriangle size={13} className="shrink-0 mr-1 inline" />
              {flag}
            </Badge>
          ))}
        </div>
      )}

      {/* Draft Sales Tax warning */}
      {isDraft && (!(invoice as any).customer_has_tax_code && (customer ? !(customer as any).default_tax_code : true)) && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs font-medium text-amber-800">
          <AlertTriangle size={16} className="text-amber-600 shrink-0" />
          <span>No sales tax applied – customer has no tax code.</span>
        </div>
      )}

      {/* Payment Terms fallback warning */}
      {invoice.has_custom_payment_terms === false && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs font-medium text-amber-800">
          <AlertTriangle size={16} className="text-amber-600 shrink-0" />
          <span>Customer has no agreed payment terms. Company default terms (30 days) applied.</span>
        </div>
      )}

      {/* Overview Grid */}
      <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
        <Card className="p-4 space-y-1">
          <span className="text-xs text-slate-400 font-medium block">Customer</span>
          <Link
            to={`/app/customers/${invoice.customer}`}
            className="text-sm font-semibold text-brand-700 hover:underline flex items-center gap-1.5"
          >
            <User size={14} />
            {customer?.name || 'Customer Profile'}
          </Link>
          {Boolean(customer?.ntn || customer?.strn || customer?.cnic) && (
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-slate-500 font-mono pt-0.5">
              {[
                customer?.ntn && `NTN: ${customer.ntn}`,
                (customer?.strn || (customer as any)?.tax_registration_no) && `STRN: ${customer?.strn || (customer as any)?.tax_registration_no}`,
                customer?.cnic && `CNIC: ${customer.cnic}`,
              ]
                .filter(Boolean)
                .map((item, idx) => (
                  <span key={idx} className="inline-flex items-center whitespace-nowrap">
                    {idx > 0 && <span className="text-slate-400 mr-2 select-none">·</span>}
                    <span>{item}</span>
                  </span>
                ))}
            </div>
          )}
        </Card>

        <Card className="p-4 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium block">Customer PO / Ref</span>
            {isDraft && canWrite && !editingPo && (
              <button
                type="button"
                onClick={() => {
                  setPoInput(invoice.customer_po_reference || '');
                  setEditingPo(true);
                }}
                className="text-xs text-brand-600 hover:text-brand-800 flex items-center gap-1"
              >
                <Edit2 size={11} /> Edit
              </button>
            )}
          </div>
          {editingPo ? (
            <div className="flex items-center gap-1.5 pt-0.5">
              <Input
                value={poInput}
                onChange={(e) => setPoInput(e.target.value)}
                placeholder="PO-XYZ-2026-..."
                className="text-xs font-mono h-7 py-1 px-2"
                autoFocus
              />
              <Button size="xs" variant="primary" onClick={handleSavePo} disabled={poSaving}>
                Save
              </Button>
              <Button size="xs" variant="secondary" onClick={() => setEditingPo(false)} disabled={poSaving}>
                Cancel
              </Button>
            </div>
          ) : (
            <span className="text-sm font-semibold font-mono text-slate-800 block">
              {invoice.customer_po_reference || <span className="text-slate-400 font-normal italic">None</span>}
            </span>
          )}
          {((customer as any)?.contacts?.find((c: any) => c.contact_role === 'billing') || (customer as any)?.contacts?.[0]) && (
            <span className="text-[11px] text-slate-500 block truncate" title={((customer as any)?.contacts?.find((c: any) => c.contact_role === 'billing') || (customer as any)?.contacts?.[0])?.name}>
              Contact: {((customer as any)?.contacts?.find((c: any) => c.contact_role === 'billing') || (customer as any)?.contacts?.[0])?.name}
            </span>
          )}
        </Card>

        <Card className="p-4 space-y-1">
          <span className="text-xs text-slate-400 font-medium block">Invoice Status</span>
          <div className="pt-0.5">
            <StatusBadge status={invoice.status} />
          </div>
        </Card>

        <Card className="p-4 space-y-1">
          <span className="text-xs text-slate-400 font-medium block">Billing Basis</span>
          <span className="text-sm font-semibold text-slate-800 capitalize block">
            {invoice.billing_basis.replace('_', ' ')}
          </span>
        </Card>

        <Card className="p-4 space-y-1">
          <span className="text-xs text-slate-400 font-medium block">
            {isDraft ? 'Draft Total' : 'Current Balance'}
          </span>
          <span className="text-base font-bold text-slate-900 font-mono block">
            {isDraft ? (
              formatCurrency(invoice.total_amount)
            ) : invoice.status === 'cancelled' ? (
              <span className="text-slate-400 text-sm font-normal">Cancelled</span>
            ) : (
              balance != null ? formatCurrency(balance) : formatCurrency(invoice.total_amount)
            )}
          </span>
          <span className="text-[11px] text-slate-400 block">
            {isDraft ? 'Not posted' : 'Invoice balance due'}
          </span>
        </Card>
      </div>

      {/* Invoice Lines Section */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Line Items</h3>
            <p className="text-xs text-slate-500">Billable job charges, freight rates, and rental items.</p>
          </div>
          {isDraft && canWrite && (
            <Button
              variant="secondary"
              size="sm"
              icon={Plus}
              onClick={handleOpenAddLineModal}
            >
              Add Line Item
            </Button>
          )}
        </div>

        <DataTable<InvoiceLine>
          columns={lineColumns}
          data={invoice.lines || []}
          keyField={(l) => l.id}
          emptyTitle="No line items on this invoice"
          emptyDescription={isDraft ? 'Click "Add Line Item" to add charges.' : 'This invoice has no lines.'}
        />

        {/* Totals Summary Footer */}
        <div className="border-t border-slate-100 pt-4 flex flex-col items-end gap-1.5 text-xs text-slate-600">
          <div className="flex justify-between w-64">
            <span>Subtotal:</span>
            <span className="font-mono font-medium">{formatCurrency(invoice.subtotal)}</span>
          </div>
          {parseFloat(invoice.discount_amount) > 0 && (
            <div className="flex justify-between w-64 text-rose-600">
              <span>Total Discount:</span>
              <span className="font-mono font-medium">-{formatCurrency(invoice.discount_amount)}</span>
            </div>
          )}
          <div className="flex justify-between w-64">
            <span>Sales Tax:</span>
            <span className="font-mono font-medium">{formatCurrency(invoice.tax_amount)}</span>
          </div>

          <div className="flex justify-between w-64 border-t border-slate-200 pt-1.5 text-sm font-bold text-slate-900">
            <span>Grand Total:</span>
            <span className="font-mono text-brand-900">{formatCurrency(invoice.total_amount)}</span>
          </div>
        </div>
      </Card>

      {/* Credit & Debit Notes Section */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Credit & Debit Notes</h3>
            <p className="text-xs text-slate-500">Adjustments, disputes, or supplemental charges against this invoice.</p>
          </div>
          {invoice.status !== 'cancelled' && canNotes && (
            <Button
              variant="secondary"
              size="sm"
              icon={Plus}
              onClick={() => setNoteModalOpen(true)}
            >
              Issue Note
            </Button>
          )}
        </div>

        <DataTable<CreditDebitNote>
          columns={noteColumns}
          data={notes}
          keyField={(n) => n.id}
          emptyTitle="No credit or debit notes"
          emptyDescription="Issue an adjustment note using the button above if required."
        />
      </Card>

      {/* Add Line Modal */}
      <Modal
        open={addLineModalOpen}
        onClose={() => setAddLineModalOpen(false)}
        title="Add Invoice Line Item"
        subtitle="Specify charge description, quantity, and rate."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAddLineModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleAddLineSubmit} loading={actionBusy}>
              Add Line
            </Button>
          </div>
        }
      >
        <form onSubmit={handleAddLineSubmit} className="space-y-4">
          <Field label="Description" error={lineErrors.description} required>
            <Input
              value={lineDesc}
              onChange={(e) => setLineDesc(e.target.value)}
              placeholder="e.g. Standard Freight Cargo Delivery"
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Charge Type">
              <Select
                value={lineChargeType}
                onChange={(e) => setLineChargeType(e.target.value as ChargeType)}
                options={CHARGE_TYPE_OPTIONS}
              />
            </Field>

            <Field label="Quantity" error={lineErrors.quantity} required>
              <Input
                type="number"
                step="0.01"
                min="0.01"
                value={lineQty}
                onChange={(e) => setLineQty(e.target.value)}
              />
            </Field>
          </div>

          {lineChargeType === 'other' && (
            <Field label="Specify charge" error={lineErrors.other_charge_label} required>
              <Input
                value={lineOtherLabel}
                onChange={(e) => setLineOtherLabel(e.target.value)}
                placeholder="e.g. Loading labour, Detention"
                maxLength={100}
                error={!!lineErrors.other_charge_label}
              />
            </Field>
          )}

          <div className="grid grid-cols-2 gap-4">
            <Field label={`Unit Rate (${currencyCode})`} error={lineErrors.rate} required>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={lineRate}
                onChange={(e) => setLineRate(e.target.value)}
                placeholder="0.00"
              />
            </Field>

            <Field label={`Discount Amount (${currencyCode})`}>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={lineDiscount}
                onChange={(e) => setLineDiscount(e.target.value)}
                placeholder="0.00"
              />
            </Field>
          </div>

          <Field label="Sales Tax Code">
            <Select
              value={lineTaxCodeId}
              onChange={(e) => setLineTaxCodeId(e.target.value)}
              options={[
                { label: 'No Sales Tax (0%)', value: '' },
                ...validTaxCodes.map((tc) => ({
                  label: `${tc.name || tc.code} (${Number(tc.rate_percent).toFixed(1)}%)`,
                  value: tc.id,
                })),
              ]}
              emptyHint={{ entityName: 'Tax Codes', createHref: '/app/admin/settings?tab=tax-codes', hasPermission: can('platform:write') || can('billing:write') }}
            />
          </Field>

        </form>
      </Modal>

      {/* Set Line Discount Modal */}
      <Modal
        open={discountModalOpen}
        onClose={() => setDiscountModalOpen(false)}
        title="Set Line Discount"
        subtitle="Update the line discount amount."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDiscountModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleSetDiscountSubmit} loading={actionBusy}>
              Apply Discount
            </Button>
          </div>
        }
      >
        <form onSubmit={handleSetDiscountSubmit} className="space-y-4">
          <Field label={`Discount Amount (${currencyCode})`} required>
            <Input
              type="number"
              step="0.01"
              min="0"
              value={discountValue}
              onChange={(e) => setDiscountValue(e.target.value)}
              placeholder="0.00"
            />
          </Field>
        </form>
      </Modal>

      {/* Create Note Modal */}
      <Modal
        open={noteModalOpen}
        onClose={() => setNoteModalOpen(false)}
        title="Issue Credit / Debit Note"
        subtitle={`Apply an adjustment to invoice ${invoice.invoice_no}.`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setNoteModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateNoteSubmit} loading={actionBusy}>
              Issue Note
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateNoteSubmit} className="space-y-4">
          <Field label="Note Type" required>
            <Select
              value={noteType}
              onChange={(e) => setNoteType(e.target.value as NoteType)}
              options={[
                { label: 'Credit Note (Refund / Deduction)', value: 'credit' },
                { label: 'Debit Note (Supplemental Charge)', value: 'debit' },
              ]}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label={`Adjustment Amount (${currencyCode})`} error={noteErrors.amount} required>
              <Input
                type="number"
                step="0.01"
                min="0.01"
                value={noteAmount}
                onChange={(e) => setNoteAmount(e.target.value)}
                placeholder="0.00"
              />
            </Field>

            <Field label={`Tax Amount (${currencyCode})`}>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={noteTaxAmount}
                onChange={(e) => setNoteTaxAmount(e.target.value)}
                placeholder="0.00"
              />
            </Field>
          </div>

          <Field label="Reason" error={noteErrors.reason} required>
            <Input
              value={noteReason}
              onChange={(e) => setNoteReason(e.target.value)}
              placeholder="e.g. Detention waiver, cargo damage adjustment"
            />
          </Field>
        </form>
      </Modal>

      {/* Printable Sales Tax Invoice (A4 Portrait Print Optimized) */}
      <div id="tax-invoice-print" className="hidden print:block bg-white text-slate-900 font-sans text-[11px] leading-tight">
        <style>{`
          @page {
            size: A4 portrait;
            margin: 10mm 8mm;
          }
          @media print {
            html, body {
              margin: 0 !important;
              padding: 0 !important;
              background: #ffffff !important;
              -webkit-print-color-adjust: exact;
              print-color-adjust: exact;
            }
            body * {
              visibility: hidden;
            }
            #tax-invoice-print, #tax-invoice-print * {
              visibility: visible;
            }
            #tax-invoice-print {
              position: absolute;
              left: 0;
              top: 0;
              width: 100% !important;
              max-width: 100% !important;
              box-sizing: border-box !important;
              margin: 0 !important;
              padding: 0 !important;
              background: #ffffff !important;
            }
          }
        `}</style>

        {/* Header */}
        <div className="flex justify-between items-start border-b border-slate-300 pb-3 mb-4">
          <div>
            <h1 className="text-xl font-bold uppercase tracking-wider text-slate-900">SALES TAX INVOICE</h1>
            <p className="text-sm font-semibold text-slate-800 mt-0.5">{currentCompany?.name || 'MOMENTUM LOGISTICS'}</p>
            <p className="text-[11px] text-slate-600">{currentCompany?.legal_name || 'Momentum Logistics Pvt. Ltd.'}</p>
            <p className="text-[11px] font-mono font-bold text-slate-800 mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <span className="whitespace-nowrap">NTN: {currentCompany?.ntn || '—'}</span>
              <span className="text-slate-400 select-none">·</span>
              <span className="whitespace-nowrap">STRN: {currentCompany?.strn || currentCompany?.tax_registration_no || '—'}</span>
            </p>
          </div>
          <div className="text-right">
            <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-200 inline-block text-left min-w-[210px] text-xs">
              <div className="flex justify-between gap-3">
                <span className="text-slate-500 font-medium">Invoice No:</span>
                <span className="font-mono font-bold">{invoice.invoice_no}</span>
              </div>
              <div className="flex justify-between gap-3 mt-1">
                <span className="text-slate-500 font-medium">Issue Date:</span>
                <span>{formatDate(invoice.invoice_date, 'long')}</span>
              </div>
              <div className="flex justify-between gap-3 mt-1">
                <span className="text-slate-500 font-medium">Due Date:</span>
                <span>{formatDate(invoice.due_date, 'long')}</span>
              </div>
              {invoice.customer_po_reference && (
                <div className="flex justify-between gap-3 mt-1 border-t border-slate-200 pt-1">
                  <span className="text-slate-500 font-medium">PO Reference:</span>
                  <span className="font-mono font-semibold">{invoice.customer_po_reference}</span>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Bill To / Customer Details */}
        <div className="grid grid-cols-2 gap-6 mb-4 p-3 bg-slate-50 rounded-lg border border-slate-200 text-xs">
          <div>
            <h3 className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-0.5">Customer / Bill To</h3>
            <p className="text-sm font-bold text-slate-900">{customer?.name || 'Customer Profile'}</p>
            <p className="text-[11px] text-slate-600">Customer Code: {customer?.customer_code || '—'}</p>
            <p className="text-[11px] text-slate-600 mt-0.5 font-mono flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <span className="whitespace-nowrap">NTN: {customer?.ntn || '—'}</span>
              <span className="text-slate-400 select-none">·</span>
              <span className="whitespace-nowrap">STRN: {customer?.strn || customer?.tax_registration_no || 'Non-registered'}</span>
              {customer?.cnic && (
                <>
                  <span className="text-slate-400 select-none">·</span>
                  <span className="whitespace-nowrap">CNIC: {customer.cnic}</span>
                </>
              )}
            </p>
          </div>
          <div>
            <h3 className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-0.5">Billing Contact & References</h3>
            <p className="text-[11px] text-slate-700">
              <span className="text-slate-500">Billing Contact:</span>{' '}
              {((customer as any)?.contacts?.find((c: any) => c.contact_role === 'billing') || (customer as any)?.contacts?.[0])?.name || customer?.name || '—'}
            </p>
            <p className="text-[11px] text-slate-700 mt-0.5">
              <span className="text-slate-500">PO Number:</span>{' '}
              <span className="font-mono font-semibold">{invoice.customer_po_reference || '—'}</span>
            </p>
            <p className="text-[11px] text-slate-700 mt-0.5">
              <span className="text-slate-500">Payment Terms:</span>{' '}
              {customer?.payment_terms_days != null ? `${customer.payment_terms_days} Days` : '30 Days (Standard)'}
            </p>
          </div>
        </div>

        {/* Line Items Table (Strict table-fixed with allocated % widths) */}
        <table className="table-fixed w-full text-left border-collapse border border-slate-300 mb-4 text-[10px]">
          <thead>
            <tr className="bg-slate-100 text-slate-700 uppercase font-semibold text-[9.5px] border-b border-slate-300">
              <th className="w-[4%] p-1.5 border-r border-slate-300 text-center">#</th>
              <th className="w-[23%] p-1.5 border-r border-slate-300">Description</th>
              <th className="w-[13%] p-1.5 border-r border-slate-300">Job / Trip / PO</th>
              <th className="w-[6%] p-1.5 border-r border-slate-300 text-right">Qty</th>
              <th className="w-[10%] p-1.5 border-r border-slate-300 text-right">{`Rate (${currencyCode})`}</th>
              <th className="w-[11%] p-1.5 border-r border-slate-300 text-right">{`Amount (${currencyCode})`}</th>
              <th className="w-[12%] p-1.5 border-r border-slate-300 text-left">Sales Tax Code & Rate</th>
              <th className="w-[10%] p-1.5 border-r border-slate-300 text-right">{`Sales Tax (${currencyCode})`}</th>
              <th className="w-[11%] p-1.5 text-right">{`Total (${currencyCode})`}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {((invoice.lines || []) as InvoiceLine[]).map((line, idx) => (
              <tr key={line.id} className="hover:bg-slate-50">
                <td className="p-1.5 border-r border-slate-200 font-mono text-center">{idx + 1}</td>
                <td className="p-1.5 border-r border-slate-200 break-words">
                  <span className="font-medium text-slate-900 block leading-tight">{line.description}</span>
                  <span className="text-[9px] text-slate-500 capitalize">
                    {line.charge_type === 'other' ? ((line as any).other_charge_label || 'Other') : line.charge_type.replace('_', ' ')}
                  </span>
                </td>
                <td className="p-1.5 border-r border-slate-200 font-mono text-[9.5px] break-words">
                  {(line as any).job_no && <div>Job: {(line as any).job_no}</div>}
                  {(line as any).trip_no && <div>Trip: {(line as any).trip_no}</div>}
                  {((line as any).job_po_reference || invoice.customer_po_reference) && (
                    <div className="text-[9px] text-slate-500">PO: {(line as any).job_po_reference || invoice.customer_po_reference}</div>
                  )}
                  {!(line as any).job_no && !(line as any).trip_no && !((line as any).job_po_reference || invoice.customer_po_reference) && '—'}
                </td>
                <td className="p-1.5 border-r border-slate-200 text-right font-mono">{Number(line.quantity).toFixed(2)}</td>
                <td className="p-1.5 border-r border-slate-200 text-right font-mono">{formatCurrency(line.rate)}</td>
                <td className="p-1.5 border-r border-slate-200 text-right font-mono">{formatCurrency(line.amount)}</td>
                <td className="p-1.5 border-r border-slate-200 text-left break-words">
                  {(() => {
                    const tc = taxCodes.find((t) => t.id === line.tax_code);
                    const name = line.tax_code_name || tc?.name || line.tax_code_code || tc?.code || 'None';
                    const rate = line.tax_rate != null ? Number(line.tax_rate).toFixed(1) : (tc?.rate_percent != null ? Number(tc.rate_percent).toFixed(1) : '0.0');
                    return (
                      <div>
                        <span className="font-medium text-slate-800 block text-[9.5px] leading-tight">{name}</span>
                        <span className="text-[9px] text-slate-500 font-mono">({rate}%)</span>
                      </div>
                    );
                  })()}
                </td>
                <td className="p-1.5 border-r border-slate-200 text-right font-mono">{formatCurrency(line.tax_amount)}</td>
                <td className="p-1.5 text-right font-mono font-bold text-slate-900">{formatCurrency(line.line_total)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Totals Summary */}
        <div className="flex justify-end mb-4">
          <div className="w-64 bg-slate-50 p-3 rounded-lg border border-slate-200 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-600">Subtotal (excl. tax):</span>
              <span className="font-mono font-semibold">{formatCurrency(invoice.subtotal)}</span>
            </div>
            {parseFloat(invoice.discount_amount) > 0 && (
              <div className="flex justify-between text-rose-600">
                <span>Total Discount:</span>
                <span className="font-mono">-{formatCurrency(invoice.discount_amount)}</span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-slate-600">Sales Tax Total:</span>
              <span className="font-mono font-semibold">{formatCurrency(invoice.tax_amount)}</span>
            </div>
            <div className="flex justify-between border-t border-slate-300 pt-1.5 text-xs font-bold text-slate-900">
              <span>{`Grand Total (${currencyCode}):`}</span>
              <span className="font-mono text-brand-900">{formatCurrency(invoice.total_amount)}</span>
            </div>
          </div>
        </div>

        {/* Footer Notes */}
        <div className="border-t border-slate-200 pt-3 text-[9px] text-slate-500 flex justify-between items-center">
          <div>
            {Boolean(currentCompany?.bank_name || currentCompany?.bank_account_title || currentCompany?.bank_account_no || currentCompany?.bank_iban) && (
              <p className="font-medium">
                Bank Details:{' '}
                {[
                  currentCompany?.bank_name,
                  currentCompany?.bank_account_title && `Title: ${currentCompany.bank_account_title}`,
                  currentCompany?.bank_account_no && `A/C: ${currentCompany.bank_account_no}`,
                  currentCompany?.bank_iban && `IBAN: ${currentCompany.bank_iban}`,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
            )}
            <p>Payment terms apply. Thank you for your business.</p>
          </div>
          <div className="text-right">
            <p>Generated electronically by Momentum Logistics ERP 2.0</p>
          </div>
        </div>
      </div>
    </div>
  );
}
export default InvoiceDetailPage;
