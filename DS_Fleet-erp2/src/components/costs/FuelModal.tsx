import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import { financeApi } from '@/lib/financeApi';
import {
  formatCurrency,
  toUTCFromCompanyTime,
  toCompanyDateTimeLocal,
  getCompanyDateTimeNow,
} from '@/lib/format';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage } from '@/lib/errorUtils';
import {
  costsApi,
  type FuelTransaction,
  type FuelTransactionRequest,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults,
  type Vehicle,
  type Driver,
  type Location,
  type VendorLookupItem,
  type Document,
} from '@/lib/masterdataApi';
import { opsApi, type Trip } from '@/lib/opsApi';

interface FuelModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (fuel: FuelTransaction) => void;
  fuelToEdit?: FuelTransaction | null;
  prefill?: {
    tripId?: string;
    vehicleId?: string;
    driverId?: string;
    branchId?: string;
  };
}

const FUEL_TYPES = [
  { label: 'Diesel', value: 'diesel' },
  { label: 'Petrol', value: 'petrol' },
  { label: 'CNG', value: 'cng' },
  { label: 'Other', value: 'other' },
];

const OPEN_STATUSES = new Set(['created', 'dispatched', 'started', 'in_transit', 'arrived', 'delivered']);
const RECENT_CLOSED_STATUSES = new Set(['return_closed', 'verified']);

export function FuelModal({
  open,
  onClose,
  onSuccess,
  fuelToEdit,
  prefill,
}: FuelModalProps) {
  const toast = useToast();
  const { user, currentCompany, can } = useAuth();
  const companyId = currentCompany?.id || user?.companies?.[0]?.id || '';
  const { currencyCode } = getAppSettings();
  const { branches, defaultBranchId } = useBranches(companyId);
  const [retryingPosting, setRetryingPosting] = useState(false);

  // Lists
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [fuelStations, setFuelStations] = useState<Location[]>([]);
  const [fuelVendors, setFuelVendors] = useState<VendorLookupItem[]>([]);
  const [documents, setDocuments] = useState<Document[]>([]);

  // Form states
  const [branchId, setBranchId] = useState('');
  const [vehicleId, setVehicleId] = useState('');
  const [driverId, setDriverId] = useState('');
  const [tripId, setTripId] = useState('');
  const [fuelStationId, setFuelStationId] = useState('');
  const [vendorId, setVendorId] = useState('');
  const [fuelType, setFuelType] = useState<'diesel' | 'petrol' | 'cng' | 'other'>('diesel');
  const [transactedAt, setTransactedAt] = useState('');
  const [odometerKm, setOdometerKm] = useState('');
  const [litres, setLitres] = useState('');
  const [ratePerLitre, setRatePerLitre] = useState('');
  const [receiptDocId, setReceiptDocId] = useState('');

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

    // Load masterdata
    masterdataApi.vehicles.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setVehicles(extractResults(res));
    }).catch(() => {});

    masterdataApi.drivers.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setDrivers(extractResults(res));
    }).catch(() => {});

    opsApi.trips.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setTrips(extractResults(res));
    }).catch(() => {});

    masterdataApi.locations.list({ page_size: 200 }).then((res) => {
      if (!cancelled) {
        const allLocs = extractResults(res);
        setFuelStations(allLocs.filter((l) => l.location_type === 'fuel_station'));
      }
    }).catch(() => {});

    masterdataApi.vendors.lookup().then((res) => {
      if (!cancelled) {
        const allVendors = extractResults(res);
        const fuelOnly = allVendors.filter((v) => v.vendor_type === 'fuel');
        setFuelVendors(fuelOnly.length > 0 ? fuelOnly : allVendors);
      }
    }).catch(() => {});

    masterdataApi.documents.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setDocuments(extractResults(res));
    }).catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [open]);

  // Initialize or reset form values only when newly opened or entity switched (#45)
  useEffect(() => {
    if (!open) {
      prevOpenRef.current = false;
      prevEditIdRef.current = undefined;
      setIsDirty(false);
      setError(null);
      return;
    }

    const currentKey = fuelToEdit ? fuelToEdit.id : '__NEW__';
    if (prevOpenRef.current && prevEditIdRef.current === currentKey) {
      // Form already open and initialized; ignore background re-renders / focus sync
      return;
    }

    prevOpenRef.current = true;
    prevEditIdRef.current = currentKey;

    if (fuelToEdit) {
      setBranchId(fuelToEdit.branch || defaultBranchId || '');
      setVehicleId(fuelToEdit.vehicle || '');
      setDriverId(fuelToEdit.driver || '');
      setTripId(fuelToEdit.trip || '');
      setFuelStationId(fuelToEdit.fuel_station_location || '');
      setVendorId(fuelToEdit.vendor || '');
      setFuelType((fuelToEdit.fuel_type as any) || 'diesel');
      setTransactedAt(
        fuelToEdit.transacted_at
          ? toCompanyDateTimeLocal(fuelToEdit.transacted_at)
          : getCompanyDateTimeNow(),
      );
      setOdometerKm(fuelToEdit.odometer_km != null ? String(fuelToEdit.odometer_km) : '');
      setLitres(fuelToEdit.litres != null ? String(fuelToEdit.litres) : '');
      setRatePerLitre(fuelToEdit.rate_per_litre != null ? String(fuelToEdit.rate_per_litre) : '');
      setReceiptDocId(fuelToEdit.receipt_document || '');
      setIsDirty(false);
      setError(null);
    } else {
      // New Draft
      setBranchId(prefill?.branchId || defaultBranchId || (branches[0]?.id ?? ''));
      setVehicleId(prefill?.vehicleId || '');
      setDriverId(prefill?.driverId || '');
      setTripId(prefill?.tripId || '');
      setFuelStationId('');
      setVendorId('');
      setFuelType('diesel');
      setTransactedAt(getCompanyDateTimeNow());
      setOdometerKm('');
      setLitres('');
      setRatePerLitre('');
      setReceiptDocId('');
      setIsDirty(false);
      setError(null);
    }
  }, [open, fuelToEdit, prefill, defaultBranchId, branches]);

  // When a trip is prefilled or selected, auto-populate vehicle and driver if not set
  const handleTripChange = (selectedTripId: string) => {
    setTripId(selectedTripId);
    setIsDirty(true);
    if (!selectedTripId) return;

    const t = trips.find((item) => item.id === selectedTripId);
    if (t) {
      if (t.vehicle && (!vehicleId || vehicleId !== t.vehicle)) {
        setVehicleId(t.vehicle);
      }
      if (t.driver && (!driverId || driverId !== t.driver)) {
        setDriverId(t.driver);
      }
      if (t.branch && (!branchId || branchId !== t.branch)) {
        setBranchId(t.branch);
      }
    }
  };

  // Filter and sort trips for the selected vehicle or driver
  // User note: list selected vehicle's (or driver's) trips: open trips first, then recently closed (return_closed/verified)
  const candidateTrips = useMemo(() => {
    let list = trips;
    if (vehicleId) {
      list = list.filter((t) => t.vehicle === vehicleId);
    } else if (driverId) {
      list = list.filter((t) => t.driver === driverId);
    }

    return [...list].sort((a, b) => {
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
  }, [trips, vehicleId, driverId]);

  // Calculated total cost
  const totalCost = useMemo(() => {
    const l = parseFloat(litres);
    const r = parseFloat(ratePerLitre);
    if (isNaN(l) || isNaN(r) || l <= 0 || r <= 0) return 0;
    return Math.round(l * r * 100) / 100;
  }, [litres, ratePerLitre]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!can('fuel:write')) {
      setError('You do not have permission fuel:write to create or edit fuel records.');
      return;
    }

    if (!vehicleId) {
      setError('Please select a vehicle.');
      return;
    }

    const l = parseFloat(litres);
    if (isNaN(l) || l <= 0) {
      setError('Please enter a valid fuel quantity in litres greater than 0.');
      return;
    }

    const r = parseFloat(ratePerLitre);
    if (isNaN(r) || r <= 0) {
      setError('Please enter a valid rate per litre greater than 0.');
      return;
    }

    const branch = branchId || defaultBranchId || branches[0]?.id;
    if (!branch) {
      setError('Please select an operating branch.');
      return;
    }

    // Verify trip vehicle match if trip is selected
    if (tripId) {
      const selectedTrip = trips.find((t) => t.id === tripId);
      if (selectedTrip && selectedTrip.vehicle && selectedTrip.vehicle !== vehicleId) {
        setError(
          `Selected trip ${selectedTrip.trip_no} is assigned to vehicle unit ${selectedTrip.vehicle_unit_no}. It must match the chosen vehicle.`,
        );
        return;
      }
    }

    setSaving(true);
    setError(null);

    const payload: FuelTransactionRequest = {
      company: companyId,
      branch,
      transacted_at: toUTCFromCompanyTime(transactedAt) || new Date().toISOString(),
      vehicle: vehicleId,
      driver: driverId || null,
      trip: tripId || null,
      fuel_station_location: fuelStationId || null,
      vendor: vendorId || null,
      fuel_type: fuelType,
      odometer_km: odometerKm ? odometerKm : null,
      litres: l.toFixed(3),
      rate_per_litre: r.toFixed(4),
      receipt_document: receiptDocId || null,
      source: 'manual',
    };

    try {
      let saved: FuelTransaction;
      if (fuelToEdit?.id) {
        saved = await costsApi.fuel.update(fuelToEdit.id, payload);
      } else {
        saved = await costsApi.fuel.create(payload, { 'Idempotency-Key': idempotencyKey });
        setIdempotencyKey(crypto.randomUUID());
      }
      setIsDirty(false);
      onSuccess(saved);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to save fuel transaction.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={fuelToEdit ? `Edit Fuel Record: ${fuelToEdit.fuel_no}` : 'Record Fuel Entry'}
      subtitle="Log vehicle fuel fill-up, station / vendor, litres, and rate."
      size="lg"
      dirty={isDirty}
      footer={
        <div className="flex items-center justify-between w-full">
          <div className="text-xs text-slate-500 font-medium">
            Total Fuel Cost: <span className="font-bold text-brand-950">{formatCurrency(totalCost)}</span>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={onClose} disabled={saving}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={handleSubmit}
              disabled={saving || !can('fuel:write')}
              loading={saving}
            >
              {saving ? 'Saving...' : fuelToEdit ? 'Update Draft' : 'Save Draft'}
            </Button>
          </div>
        </div>
      }
    >
      {fuelToEdit?.control_flags && fuelToEdit.control_flags.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {fuelToEdit.control_flags.map((flag) => (
            <div
              key={flag}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-amber-50 text-amber-800 border border-amber-200 text-xs font-semibold"
            >
              <AlertTriangle size={13} className="shrink-0 text-amber-600" />
              <span>{flag}</span>
            </div>
          ))}
        </div>
      )}
      {fuelToEdit?.posting_status === 'failed' && (
        <div data-testid="posting-failure-banner" className="mb-4 rounded-lg bg-rose-50 border border-rose-200 p-3 flex items-center justify-between text-xs">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
            <span className="font-medium text-rose-800">
              Accounting entry failed: {fuelToEdit.posting_error || 'No active posting rule'}
            </span>
          </div>
          <Button
            size="sm"
            variant="secondary"
            className="border-rose-300 text-rose-800 hover:bg-rose-100"
            disabled={retryingPosting || !fuelToEdit.posting_id}
            onClick={async () => {
              if (!fuelToEdit.posting_id) return;
              setRetryingPosting(true);
              try {
                await financeApi.postings.retry(fuelToEdit.posting_id);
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

      <form onSubmit={handleSubmit} className="space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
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

          <Field label="Transacted Date & Time" required>
            <Input
              type="datetime-local"
              value={transactedAt}
              onChange={(e) => {
                setTransactedAt(e.target.value);
                setIsDirty(true);
              }}
              required
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Vehicle" required hint="Prime mover or fleet vehicle being refueled.">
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
              placeholder="Select vehicle..."
              emptyHint={{ entityName: 'Vehicles', createHref: '/app/fleet/vehicles', hasPermission: can('fleet:write') }}
            />
          </Field>

          <Field label="Driver" hint="Driver executing the fill-up.">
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

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field
            label="Linked Trip"
            hint={
              vehicleId
                ? 'Showing open trips first, then recently closed trips for selected vehicle.'
                : 'Select a vehicle to filter trips.'
            }
          >
            <Select
              value={tripId}
              onChange={(e) => handleTripChange(e.target.value)}
              options={candidateTrips.map((t) => ({
                label: `${t.trip_no} • ${t.status.toUpperCase()} (${t.vehicle_unit_no})`,
                value: t.id,
              }))}
              placeholder="Optional: link to trip..."
            />
          </Field>

          <Field label="Fuel Type" required>
            <Select
              value={fuelType}
              onChange={(e) => {
                setFuelType(e.target.value as any);
                setIsDirty(true);
              }}
              options={FUEL_TYPES}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Fuel Station" hint="Locations categorized as fuel stations.">
            <Select
              value={fuelStationId}
              onChange={(e) => {
                setFuelStationId(e.target.value);
                setIsDirty(true);
              }}
              options={fuelStations.map((s) => ({
                label: s.name,
                value: s.id,
              }))}
              placeholder="Select fuel station..."
              emptyHint={{
                entityName: 'Fuel Stations',
                createHref: '/app/locations',
                hasPermission: can('locations:write') || can('fuel:write'),
              }}
            />
          </Field>

          <Field label="Fuel Vendor" hint="Fuel supply vendor.">
            <Select
              value={vendorId}
              onChange={(e) => {
                setVendorId(e.target.value);
                setIsDirty(true);
              }}
              options={fuelVendors.map((v) => ({
                label: v.name,
                value: v.id,
              }))}
              placeholder="Optional: select fuel vendor..."
              emptyHint={{ entityName: 'Vendors', createHref: '/app/vendors', hasPermission: can('vendors:write') }}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 border-t border-slate-100 pt-3">
          <Field label="Odometer (km)" hint="Vehicle odometer reading at fill-up.">
            <Input
              type="number"
              step="0.1"
              min="0"
              placeholder="e.g. 102450.0"
              value={odometerKm}
              onChange={(e) => {
                setOdometerKm(e.target.value);
                setIsDirty(true);
              }}
            />
          </Field>

          <Field label="Litres" required hint="Quantity of fuel pumped.">
            <Input
              type="number"
              step="0.001"
              min="0.001"
              placeholder="e.g. 150.000"
              value={litres}
              onChange={(e) => {
                setLitres(e.target.value);
                setIsDirty(true);
              }}
              required
            />
          </Field>

          <Field label="Rate per Litre" required hint={`Price per litre in ${currencyCode}.`}>
            <Input
              type="number"
              step="0.0001"
              min="0.0001"
              placeholder="e.g. 3.2500"
              value={ratePerLitre}
              onChange={(e) => {
                setRatePerLitre(e.target.value);
                setIsDirty(true);
              }}
              required
            />
          </Field>
        </div>

        <div className="rounded-lg bg-slate-50 border border-slate-200 p-3.5 flex items-center justify-between">
          <div>
            <span className="text-slate-500 font-medium block">Total Amount (Litres × Rate)</span>
            <span className="text-xs text-slate-400">Calculated automatically for accounting entry.</span>
          </div>
          <span className="text-base font-bold text-brand-900 font-display">
            {formatCurrency(totalCost)}
          </span>
        </div>

        <div className="border-t border-slate-100 pt-3">
          <Field
            label="Receipt Document"
            hint="Optional select of an existing document record (receipt / invoice scan)."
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
      </form>
    </Modal>
  );
}
