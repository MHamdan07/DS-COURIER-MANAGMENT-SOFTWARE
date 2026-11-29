import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import { formatCurrency, getCompanyToday } from '@/lib/format';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage } from '@/lib/errorUtils';
import { financeApi } from '@/lib/financeApi';
import {
  costsApi,
  type Expense,
  type ExpenseRequest,
  type ExpenseCategory,
  type DriverAdvance,
  type CostCentre,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults,
  type VendorLookupItem,
  type Document,
  type Vehicle,
  type Driver,
} from '@/lib/masterdataApi';
import { opsApi, type Trip, type Job } from '@/lib/opsApi';

interface ExpenseModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (expense: Expense) => void;
  expenseToEdit?: Expense | null;
  prefill?: {
    tripId?: string;
    jobId?: string;
    vehicleId?: string;
    driverId?: string;
    branchId?: string;
  };
}

const OPEN_STATUSES = new Set(['created', 'dispatched', 'started', 'in_transit', 'arrived', 'delivered']);
const RECENT_CLOSED_STATUSES = new Set(['return_closed', 'verified']);

export function ExpenseModal({
  open,
  onClose,
  onSuccess,
  expenseToEdit,
  prefill,
}: ExpenseModalProps) {
  const toast = useToast();
  const { user, currentCompany, can } = useAuth();
  const companyId = currentCompany?.id || user?.companies?.[0]?.id || '';
  const { currencyCode } = getAppSettings();
  const { branches, defaultBranchId } = useBranches(companyId);
  const [retryingPosting, setRetryingPosting] = useState(false);

  // Reference data
  const [categories, setCategories] = useState<ExpenseCategory[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [costCentres, setCostCentres] = useState<CostCentre[]>([]);
  const [driverAdvances, setDriverAdvances] = useState<DriverAdvance[]>([]);
  const [documents, setDocuments] = useState<Document[]>([]);

  // Form states
  const [branchId, setBranchId] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [amount, setAmount] = useState('');
  const [expenseDate, setExpenseDate] = useState('');
  const [tripId, setTripId] = useState('');
  const [jobId, setJobId] = useState('');
  const [vehicleId, setVehicleId] = useState('');
  const [driverId, setDriverId] = useState('');
  const [vendorId, setVendorId] = useState('');
  const [costCentreId, setCostCentreId] = useState('');
  const [driverAdvanceId, setDriverAdvanceId] = useState('');
  const [receiptNo, setReceiptNo] = useState('');
  const [receiptDocId, setReceiptDocId] = useState('');
  const [description, setDescription] = useState('');

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDirty, setIsDirty] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => crypto.randomUUID());
  const prevOpenRef = useRef(false);
  const prevEditIdRef = useRef<string | undefined>(undefined);

  // Load auxiliary data on open
  useEffect(() => {
    if (!open) return;
    if (!prevOpenRef.current) {
      setIdempotencyKey(crypto.randomUUID());
    }

    let cancelled = false;

    costsApi.expenseCategories.list({ page_size: 100, status: 'active' }).then((res) => {
      if (!cancelled) setCategories(extractResults(res));
    }).catch(() => {});

    opsApi.trips.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setTrips(extractResults(res));
    }).catch(() => {});

    opsApi.jobs.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setJobs(extractResults(res));
    }).catch(() => {});

    masterdataApi.vehicles.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setVehicles(extractResults(res));
    }).catch(() => {});

    masterdataApi.drivers.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setDrivers(extractResults(res));
    }).catch(() => {});

    masterdataApi.vendors.lookup().then((res) => {
      if (!cancelled) setVendors(extractResults(res));
    }).catch(() => {});

    costsApi.costCentres.list({ page_size: 100 }).then((res) => {
      if (!cancelled) setCostCentres(extractResults(res));
    }).catch(() => {});

    masterdataApi.documents.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setDocuments(extractResults(res));
    }).catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [open]);

  // Load driver advances whenever driverId changes
  useEffect(() => {
    if (!driverId) {
      setDriverAdvances([]);
      return;
    }

    let cancelled = false;
    costsApi.driverAdvances.list({ driver: driverId, page_size: 50 }).then((res) => {
      if (!cancelled) {
        const all = extractResults(res);
        // Exclude fully settled advances if desired, or show all
        setDriverAdvances(all);
      }
    }).catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [driverId]);

  // Initialize or reset form values only when newly opened or entity switched (#45)
  useEffect(() => {
    if (!open) {
      prevOpenRef.current = false;
      prevEditIdRef.current = undefined;
      setIsDirty(false);
      setError(null);
      return;
    }

    const currentKey = expenseToEdit ? expenseToEdit.id : '__NEW__';
    if (prevOpenRef.current && prevEditIdRef.current === currentKey) {
      // Form already open and initialized; ignore background re-renders / focus sync
      return;
    }

    prevOpenRef.current = true;
    prevEditIdRef.current = currentKey;

    if (expenseToEdit) {
      setBranchId(expenseToEdit.branch || defaultBranchId || '');
      setCategoryId(expenseToEdit.expense_category || '');
      setAmount(expenseToEdit.amount != null ? String(expenseToEdit.amount) : '');
      setExpenseDate(expenseToEdit.expense_date || getCompanyToday());
      setTripId(expenseToEdit.trip || '');
      setJobId(expenseToEdit.job || '');
      setVehicleId(expenseToEdit.vehicle || '');
      setDriverId(expenseToEdit.driver || '');
      setVendorId(expenseToEdit.vendor || '');
      setCostCentreId(expenseToEdit.cost_centre || '');
      setDriverAdvanceId(expenseToEdit.driver_advance || '');
      setReceiptNo(expenseToEdit.receipt_no || '');
      setReceiptDocId(expenseToEdit.receipt_document || '');
      setDescription(expenseToEdit.description || '');
      setIsDirty(false);
      setError(null);
    } else {
      setBranchId(prefill?.branchId || defaultBranchId || (branches[0]?.id ?? ''));
      setCategoryId(categories[0]?.id || '');
      setAmount('');
      setExpenseDate(getCompanyToday());
      setTripId(prefill?.tripId || '');
      setJobId(prefill?.jobId || '');
      setVehicleId(prefill?.vehicleId || '');
      setDriverId(prefill?.driverId || '');
      setVendorId('');
      setCostCentreId('');
      setDriverAdvanceId('');
      setReceiptNo('');
      setReceiptDocId('');
      setDescription('');
      setIsDirty(false);
      setError(null);
    }
  }, [open, expenseToEdit, prefill, defaultBranchId, branches, categories]);

  // If a trip is selected (or changed), auto-populate job, vehicle, and driver as read-only!
  const handleTripChange = (selectedTripId: string) => {
    setTripId(selectedTripId);
    setIsDirty(true);

    if (!selectedTripId) {
      // If trip is cleared, keep or clear linked fields
      return;
    }

    const t = trips.find((item) => item.id === selectedTripId);
    if (t) {
      if (t.job) setJobId(t.job);
      if (t.vehicle) setVehicleId(t.vehicle);
      if (t.driver) setDriverId(t.driver);
      if (t.branch && (!branchId || branchId !== t.branch)) {
        setBranchId(t.branch);
      }
    }
  };

  // Sort candidate trips: open first, then recently closed (return_closed, verified)
  const candidateTrips = useMemo(() => {
    return [...trips].sort((a, b) => {
      const aIsOpen = OPEN_STATUSES.has(a.status);
      const bIsOpen = OPEN_STATUSES.has(b.status);
      if (aIsOpen && !bIsOpen) return -1;
      if (!aIsOpen && bIsOpen) return 1;

      const aIsRecent = RECENT_CLOSED_STATUSES.has(a.status);
      const bIsRecent = RECENT_CLOSED_STATUSES.has(b.status);
      if (aIsRecent && !bIsRecent) return -1;
      if (!aIsRecent && bIsRecent) return 1;

      return new Date(b.created_at || '').getTime() - new Date(a.created_at || '').getTime();
    });
  }, [trips]);

  // Fetch trip if missing from trips list (e.g. edit mode or prefill)
  useEffect(() => {
    if (tripId && !trips.some((t) => t.id === tripId)) {
      let cancelled = false;
      opsApi.trips.get(tripId).then((res) => {
        if (!cancelled && res) {
          setTrips((prev) => (prev.some((t) => t.id === res.id) ? prev : [res, ...prev]));
        }
      }).catch(() => {});
      return () => {
        cancelled = true;
      };
    }
  }, [tripId, trips]);

  const selectedVehicleObj = vehicles.find((v) => v.id === vehicleId);
  const selectedDriverObj = drivers.find((d) => d.id === driverId);
  const selectedJobObj = jobs.find((j) => j.id === jobId);
  const selectedTripObj = trips.find((t) => t.id === tripId);

  const tripDateWarning = useMemo(() => {
    if (!selectedTripObj || !expenseDate) return null;
    const tripAny = selectedTripObj as any;

    const toLocalDateStr = (val: any): string | null => {
      if (!val) return null;
      const s = String(val).trim();
      const match = s.match(/^(\d{4}-\d{2}-\d{2})/);
      if (match) return match[1];
      const d = new Date(val);
      if (isNaN(d.getTime())) return null;
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    };

    // If trip has started, use actual start/end; otherwise use planned departure/arrival (#46)
    const hasStarted = Boolean(tripAny.start_at) || (!['created', 'dispatched'].includes(tripAny.status));
    let start: string | null = null;
    let end: string | null = null;
    let windowType = 'planned';

    if (hasStarted) {
      windowType = 'actual';
      start = toLocalDateStr(tripAny.start_at);
      end = toLocalDateStr(tripAny.end_at || tripAny.delivered_at || tripAny.arrived_at);
    } else {
      windowType = 'planned';
      start = toLocalDateStr(tripAny.planned_departure_at || tripAny.scheduled_pickup_at);
      end = toLocalDateStr(tripAny.planned_delivery_at || tripAny.scheduled_delivery_at || tripAny.eta_at);
    }

    if (start && expenseDate < start) {
      return `Warning: Expense date (${expenseDate}) is before trip ${windowType === 'actual' ? 'start' : 'planned departure'} (${start}). Saving is allowed.`;
    }
    if (end && expenseDate > end) {
      return `Warning: Expense date (${expenseDate}) is after trip ${windowType === 'actual' ? 'end' : 'planned arrival'} (${end}). Saving is allowed.`;
    }
    return null;
  }, [selectedTripObj, expenseDate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!can('expenses:write')) {
      setError('You do not have permission expenses:write to create or edit expenses.');
      return;
    }

    if (!categoryId) {
      setError('Please select an expense category.');
      return;
    }

    const parsedAmount = parseFloat(amount);
    if (isNaN(parsedAmount) || parsedAmount <= 0) {
      setError('Please enter an expense amount greater than 0.');
      return;
    }

    if (!expenseDate) {
      setError('Please select an expense date.');
      return;
    }

    const branch = branchId || defaultBranchId || branches[0]?.id;
    if (!branch) {
      setError('Please select an operating branch.');
      return;
    }

    setSaving(true);
    setError(null);

    const payload: ExpenseRequest = {
      company: companyId,
      branch,
      expense_category: categoryId,
      amount: parsedAmount.toFixed(2),
      expense_date: expenseDate,
      trip: tripId || null,
      job: jobId || null,
      vehicle: vehicleId || null,
      driver: driverId || null,
      vendor: vendorId || null,
      cost_centre: costCentreId || null,
      driver_advance: driverAdvanceId || null,
      receipt_no: receiptNo.trim() || null,
      receipt_document: receiptDocId || null,
      description: description.trim() || null,
    };

    try {
      let saved: Expense;
      if (expenseToEdit?.id) {
        saved = await costsApi.expenses.update(expenseToEdit.id, payload);
      } else {
        saved = await costsApi.expenses.create(payload, { 'Idempotency-Key': idempotencyKey });
        setIdempotencyKey(crypto.randomUUID());
      }
      setIsDirty(false);
      onSuccess(saved);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to save expense.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={expenseToEdit ? `Edit Expense: ${expenseToEdit.expense_no}` : 'Record Expense Entry'}
      subtitle="Log direct trip expenses, driver advances settlement, or fleet costs."
      size="lg"
      dirty={isDirty}
      footer={
        <div className="flex items-center justify-between w-full">
          <div className="text-xs text-slate-500 font-medium">
            Amount: <span className="font-bold text-brand-950">{formatCurrency(parseFloat(amount) || 0)}</span>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={onClose} disabled={saving}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={handleSubmit}
              disabled={saving || !can('expenses:write')}
              loading={saving}
            >
              {saving ? 'Saving...' : expenseToEdit ? 'Update Draft' : 'Save Draft'}
            </Button>
          </div>
        </div>
      }
    >
      {expenseToEdit?.posting_status === 'failed' && (
        <div data-testid="posting-failure-banner" className="mb-4 rounded-lg bg-rose-50 border border-rose-200 p-3 flex items-center justify-between text-xs">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
            <span className="font-medium text-rose-800">
              Accounting entry failed: {expenseToEdit.posting_error || 'No active posting rule'}
            </span>
          </div>
          <Button
            size="sm"
            variant="secondary"
            className="border-rose-300 text-rose-800 hover:bg-rose-100"
            disabled={retryingPosting || !expenseToEdit.posting_id}
            onClick={async () => {
              if (!expenseToEdit.posting_id) return;
              setRetryingPosting(true);
              try {
                await financeApi.postings.retry(expenseToEdit.posting_id);
                toast({
                  type: 'success',
                  title: 'Posting Retried',
                  description: 'Accounting entry has been regenerated successfully.',
                });
                onClose();
              } catch (err) {
                toast({
                  type: 'error',
                  title: 'Retry Failed',
                  description: getErrorMessage(err, 'Failed to retry accounting entry.'),
                });
              } finally {
                setRetryingPosting(false);
              }
            }}
          >
            {retryingPosting ? 'Retrying...' : 'Retry'}
          </Button>
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-rose-50 p-3 text-xs font-medium text-rose-700 border border-rose-200">
          {error}
        </div>
      )}

      {tripDateWarning && (
        <div data-testid="trip-date-warning" className="mb-4 rounded-lg bg-amber-50 p-3 text-xs font-medium text-amber-900 border border-amber-200 flex items-start gap-2">
          <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
          <span>{tripDateWarning}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Field label="Branch" required>
            <Select
              value={branchId}
              onChange={(e) => {
                setBranchId(e.target.value);
                setIsDirty(true);
              }}
              options={branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id }))}
              placeholder="Select branch..."
            />
          </Field>

          <Field label="Expense Category" required hint="Expense classification / GL mapping.">
            <Select
              value={categoryId}
              onChange={(e) => {
                setCategoryId(e.target.value);
                setIsDirty(true);
              }}
              options={categories.map((c) => ({
                label: `${c.name} (${c.code})`,
                value: c.id,
              }))}
              placeholder="Select category..."
              emptyHint={{ entityName: 'Expense Categories', createHref: '/app/admin/settings?tab=expense-categories', hasPermission: can('platform:write') || can('expenses:write') }}
            />
          </Field>

          <Field label="Expense Date" required>
            <Input
              type="date"
              value={expenseDate}
              onChange={(e) => {
                setExpenseDate(e.target.value);
                setIsDirty(true);
              }}
              required
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label={`Amount (${currencyCode})`} required hint="Total gross expense incurred.">
            <Input
              type="number"
              step="0.01"
              min="0.01"
              placeholder="e.g. 125.00"
              value={amount}
              onChange={(e) => {
                setAmount(e.target.value);
                setIsDirty(true);
              }}
              required
            />
          </Field>

          <Field
            label="Linked Trip"
            hint="Selecting a trip auto-fills linked Job, Vehicle, and Driver below."
          >
            <Select
              value={tripId}
              onChange={(e) => handleTripChange(e.target.value)}
              options={candidateTrips.map((t) => ({
                label: `${t.trip_no} • ${t.status.toUpperCase()} (${t.vehicle_unit_no || 'Unassigned'})`,
                value: t.id,
              }))}
              placeholder="Optional: link to trip..."
            />
          </Field>
        </div>

        {/* Read-only Trip contextual relations */}
        {tripId && (
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-2">
            <span className="font-semibold text-slate-700 block">Trip Linked Context (Read-Only):</span>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-[11.5px]">
              <div>
                <span className="text-slate-400 block font-medium">Job:</span>
                <span className="font-semibold text-slate-800">
                  {selectedJobObj ? `${selectedJobObj.job_no} • ${selectedJobObj.customer_name}` : jobId ? `Job ID: ${jobId.slice(0, 8)}` : 'None'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Vehicle:</span>
                <span className="font-semibold text-slate-800">
                  {selectedVehicleObj ? `${selectedVehicleObj.unit_no} (${selectedVehicleObj.registration_no || 'No Reg'})` : vehicleId ? `Unit ID: ${vehicleId.slice(0, 8)}` : 'None'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Driver:</span>
                <span className="font-semibold text-slate-800">
                  {selectedDriverObj ? `${selectedDriverObj.full_name}` : driverId ? `Driver ID: ${driverId.slice(0, 8)}` : 'None'}
                </span>
              </div>
            </div>
          </div>
        )}

        {/* If no trip is selected, allow selecting Driver and Vehicle directly */}
        {!tripId && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Vehicle" hint="Optional vehicle assignment for non-trip fleet costs.">
              <Select
                value={vehicleId}
                onChange={(e) => {
                  setVehicleId(e.target.value);
                  setIsDirty(true);
                }}
                options={vehicles.map((v) => ({
                  label: `${v.unit_no} ${v.registration_no ? `(${v.registration_no})` : ''}`,
                  value: v.id,
                }))}
                placeholder="Optional: select vehicle..."
                emptyHint={{ entityName: 'Vehicles', createHref: '/app/fleet/vehicles', hasPermission: can('fleet:write') }}
              />
            </Field>

            <Field label="Driver" hint="Optional driver who incurred the expense.">
              <Select
                value={driverId}
                onChange={(e) => {
                  setDriverId(e.target.value);
                  setIsDirty(true);
                }}
                options={drivers.map((d) => ({
                  label: `${d.full_name}${d.phone ? ` • ${d.phone}` : ''}`,
                  value: d.id,
                }))}
                placeholder="Optional: select driver..."
                emptyHint={{ entityName: 'Drivers', createHref: '/app/fleet/drivers', hasPermission: can('drivers:write') }}
              />
            </Field>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 border-t border-slate-100 pt-3">
          <Field label="Vendor" hint="Service provider / vendor.">
            <Select
              value={vendorId}
              onChange={(e) => {
                setVendorId(e.target.value);
                setIsDirty(true);
              }}
              options={vendors.map((v) => ({
                label: v.name,
                value: v.id,
              }))}
              placeholder="Optional: select vendor..."
              emptyHint={{ entityName: 'Vendors', createHref: '/app/vendors', hasPermission: can('vendors:write') }}
            />
          </Field>

          <Field label="Cost Centre" hint="Corporate cost centre allocation.">
            <Select
              value={costCentreId}
              onChange={(e) => {
                setCostCentreId(e.target.value);
                setIsDirty(true);
              }}
              options={costCentres.map((cc) => ({
                label: `${cc.name} (${cc.code})`,
                value: cc.id,
              }))}
              placeholder={costCentres.length > 0 ? 'Select cost centre...' : 'None configured'}
            />
          </Field>

          <Field
            label="Driver Advance"
            hint={
              driverId
                ? 'Settle against open advances issued to this driver.'
                : 'Select driver first to see advances.'
            }
          >
            <Select
              value={driverAdvanceId}
              onChange={(e) => {
                setDriverAdvanceId(e.target.value);
                setIsDirty(true);
              }}
              options={driverAdvances.map((da) => ({
                label: `${da.advance_no} • ${formatCurrency(da.amount)} (${da.status})`,
                value: da.id,
              }))}
              placeholder={driverAdvances.length > 0 ? 'Optional: link advance...' : 'No advances for driver'}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 border-t border-slate-100 pt-3">
          <Field label="Receipt Number" hint="Official receipt or invoice voucher number.">
            <Input
              type="text"
              placeholder="e.g. RCP-2026-90412"
              value={receiptNo}
              onChange={(e) => {
                setReceiptNo(e.target.value);
                setIsDirty(true);
              }}
            />
          </Field>

          <Field
            label="Receipt Document"
            hint="Optional select of an existing document record (scan / PDF)."
          >
            <Select
              value={receiptDocId}
              onChange={(e) => {
                setReceiptDocId(e.target.value);
                setIsDirty(true);
              }}
              options={documents.map((d) => ({
                label: `${d.document_no || d.file_name || d.document_type_name || 'Document'} (${d.id.slice(0, 8)}...)`,
                value: d.id,
              }))}
              placeholder="Optional: select attached document..."
            />
          </Field>
        </div>

        <div>
          <Field label="Description / Memo" hint="Reason or operational context for this expense.">
            <Textarea
              rows={2}
              placeholder="e.g. Motorway toll fees, NHA toll plaza, Gate pass fee..."
              value={description}
              onChange={(e) => {
                setDescription(e.target.value);
                setIsDirty(true);
              }}
            />
          </Field>
        </div>
      </form>
    </Modal>
  );
}
