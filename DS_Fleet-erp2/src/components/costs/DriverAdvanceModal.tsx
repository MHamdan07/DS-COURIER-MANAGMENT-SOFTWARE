import { useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/lib/auth';
import { formatCurrency } from '@/lib/format';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage } from '@/lib/errorUtils';
import {
  costsApi,
  type DriverAdvance,
  type DriverAdvanceRequest,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults as extractMdResults,
  type Driver,
} from '@/lib/masterdataApi';
import { opsApi, extractResults as extractOpsResults, type Trip } from '@/lib/opsApi';

const OPEN_TRIP_STATUSES = new Set(['created', 'dispatched', 'started', 'in_transit', 'arrived', 'delivered']);

interface DriverAdvanceModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (advance: DriverAdvance) => void;
  prefill?: {
    driverId?: string;
    tripId?: string;
  };
}

export function DriverAdvanceModal({
  open,
  onClose,
  onSuccess,
  prefill,
}: DriverAdvanceModalProps) {
  const { user, currentCompany, can } = useAuth();
  const companyId = currentCompany?.id || user?.companies?.[0]?.id || '';
  const { currencyCode } = getAppSettings();

  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);

  const [driverId, setDriverId] = useState('');
  const [tripId, setTripId] = useState('');
  const [amount, setAmount] = useState('');

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDirty, setIsDirty] = useState(false);

  // Load drivers and trips on modal open
  useEffect(() => {
    if (!open) return;
    let cancelled = false;

    masterdataApi.drivers.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setDrivers(extractMdResults(res));
    }).catch(() => {});

    opsApi.trips.list({ page_size: 200 }).then((res) => {
      if (!cancelled) setTrips(extractOpsResults(res));
    }).catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [open]);

  // Apply prefills or reset
  useEffect(() => {
    if (!open) {
      setIsDirty(false);
      setError(null);
      return;
    }

    setDriverId(prefill?.driverId || '');
    setTripId(prefill?.tripId || '');
    setAmount('');
    setIsDirty(false);
    setError(null);
  }, [open, prefill]);

  // Open trips for the selected driver (only open trips allowed if a trip is linked)
  const candidateTrips = useMemo(() => {
    if (!driverId) return [];
    return trips.filter((t) => t.driver === driverId && OPEN_TRIP_STATUSES.has(t.status));
  }, [trips, driverId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!can('advances:write')) {
      setError('You do not have permission advances:write to issue driver advances.');
      return;
    }

    if (!driverId) {
      setError('Please select a driver.');
      return;
    }

    const val = parseFloat(amount);
    if (isNaN(val) || val <= 0) {
      setError('Please enter a valid advance amount greater than 0.');
      return;
    }

    setSaving(true);
    setError(null);

    const payload: DriverAdvanceRequest = {
      company: companyId,
      driver: driverId,
      trip: tripId ? tripId : null,
      amount: val.toFixed(2),
    };

    try {
      const created = await costsApi.driverAdvances.issue(payload);
      setIsDirty(false);
      onSuccess(created);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to issue driver advance.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Issue Driver Cash Advance"
      subtitle="Disburse operational travel funds or per-diem advance to an assigned driver."
      size="md"
      dirty={isDirty}
      footer={
        <div className="flex items-center justify-between w-full">
          <span className="text-xs text-slate-400">
            {amount && !isNaN(parseFloat(amount)) && (
              <>Disbursing: <strong className="text-slate-700 font-mono">{formatCurrency(parseFloat(amount))}</strong></>
            )}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={onClose} disabled={saving}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={handleSubmit}
              disabled={saving || !driverId || !amount}
            >
              {saving ? 'Issuing...' : 'Issue Advance'}
            </Button>
          </div>
        </div>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
            {error}
          </div>
        )}

        <Field label="Driver" required hint="Driver receiving the cash advance funds.">
          <Select
            value={driverId}
            onChange={(e) => {
              setDriverId(e.target.value);
              setTripId('');
              setIsDirty(true);
            }}
            options={drivers.map((d) => ({
              label: `${d.full_name} (${d.employee_code || d.phone || 'No Code'})`,
              value: d.id,
            }))}
            placeholder="Select driver..."
          />
        </Field>

        <Field
          label="Linked Trip (Optional)"
          hint="Trip is optional. If provided, must be an active open trip for this driver."
        >
          <Select
            value={tripId}
            onChange={(e) => {
              setTripId(e.target.value);
              setIsDirty(true);
            }}
            options={candidateTrips.map((t) => ({
              label: `${t.trip_no} • Unit ${t.vehicle_unit_no} (${t.status.replace(/_/g, ' ')})`,
              value: t.id,
            }))}
            placeholder={
              !driverId
                ? 'Select a driver first...'
                : candidateTrips.length === 0
                  ? 'No active open trips for this driver (optional advance)'
                  : 'Optional: select open trip...'
            }
          />
        </Field>

        <Field label={`Advance Amount (${currencyCode})`} required hint="Total funds disbursed to the driver.">
          <Input
            type="number"
            step="0.01"
            min="0.01"
            placeholder="0.00"
            value={amount}
            onChange={(e) => {
              setAmount(e.target.value);
              setIsDirty(true);
            }}
          />
        </Field>
      </form>
    </Modal>
  );
}
