import { useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { Modal } from '@/components/ui/Modal';
import { useAuth } from '@/lib/auth';
import { formatCurrency, getCompanyToday } from '@/lib/format';
import { getAppSettings } from '@/lib/settings';
import { getErrorMessage } from '@/lib/errorUtils';
import {
  costsApi,
  type Incentive,
  type IncentiveRequest,
} from '@/lib/costsApi';
import {
  masterdataApi,
  extractResults as extractMdResults,
  type Driver,
} from '@/lib/masterdataApi';
import { opsApi, extractResults as extractOpsResults, type Trip } from '@/lib/opsApi';

const INCENTIVE_TYPE_SUGGESTIONS = [
  { value: 'safety', label: 'Safety (Zero Incidents / Safe Driving)' },
  { value: 'on_time', label: 'On Time (Punctual Milestone Deliveries)' },
  { value: 'mileage', label: 'Mileage (High Route Utilization)' },
  { value: 'attendance', label: 'Attendance (Full Monthly Roster Attendance)' },
  { value: 'special', label: 'Special (Ad-hoc Operational Excellence Bonus)' },
];

interface IncentiveModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (incentive: Incentive) => void;
  incentiveToEdit?: Incentive | null;
  prefill?: {
    driverId?: string;
    tripId?: string;
  };
}

export function IncentiveModal({
  open,
  onClose,
  onSuccess,
  incentiveToEdit,
  prefill,
}: IncentiveModalProps) {
  const { user, currentCompany, can } = useAuth();
  const companyId = currentCompany?.id || user?.companies?.[0]?.id || '';
  const { currencyCode } = getAppSettings();

  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);

  const [driverId, setDriverId] = useState('');
  const [tripId, setTripId] = useState('');
  const [incentiveDate, setIncentiveDate] = useState('');
  const [incentiveType, setIncentiveType] = useState('safety');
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

  // Apply edit or prefills or reset
  useEffect(() => {
    if (!open) {
      setIsDirty(false);
      setError(null);
      return;
    }

    if (incentiveToEdit) {
      setDriverId(incentiveToEdit.driver || '');
      setTripId(incentiveToEdit.trip || '');
      setIncentiveDate(incentiveToEdit.incentive_date || '');
      setIncentiveType(incentiveToEdit.incentive_type || 'safety');
      setAmount(String(incentiveToEdit.amount || ''));
      setIsDirty(false);
      setError(null);
    } else {
      setDriverId(prefill?.driverId || '');
      setTripId(prefill?.tripId || '');
      setIncentiveDate(getCompanyToday());
      setIncentiveType('safety');
      setAmount('');
      setIsDirty(false);
      setError(null);
    }
  }, [open, incentiveToEdit, prefill]);

  // Trips for the selected driver
  const candidateTrips = useMemo(() => {
    if (!driverId) return [];
    return trips.filter((t) => t.driver === driverId);
  }, [trips, driverId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!can('incentives:write')) {
      setError('You do not have permission incentives:write to record incentives.');
      return;
    }

    if (!driverId) {
      setError('Please select a driver.');
      return;
    }

    const trimmedType = incentiveType.trim();
    if (!trimmedType) {
      setError('Please provide an incentive type code or description.');
      return;
    }

    const val = parseFloat(amount);
    if (isNaN(val) || val <= 0) {
      setError('Please enter a valid incentive amount greater than 0.');
      return;
    }

    if (!incentiveDate) {
      setError('Please select an effective incentive date.');
      return;
    }

    setSaving(true);
    setError(null);

    const payload: IncentiveRequest = {
      company: companyId,
      driver: driverId,
      trip: tripId ? tripId : null,
      incentive_date: incentiveDate,
      incentive_type: trimmedType,
      amount: val.toFixed(2),
    };

    try {
      let saved: Incentive;
      if (incentiveToEdit?.id) {
        saved = await costsApi.incentives.update(incentiveToEdit.id, payload);
      } else {
        saved = await costsApi.incentives.create(payload);
      }
      setIsDirty(false);
      onSuccess(saved);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to save driver incentive.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={incentiveToEdit ? 'Edit Driver Incentive' : 'Award Driver Incentive'}
      subtitle="Record performance, safety, on-time, or route mileage bonuses for drivers."
      size="md"
      dirty={isDirty}
      footer={
        <div className="flex items-center justify-between w-full">
          <span className="text-xs text-slate-400">
            {amount && !isNaN(parseFloat(amount)) && (
              <>Bonus: <strong className="text-emerald-700 font-mono">{formatCurrency(parseFloat(amount))}</strong></>
            )}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={onClose} disabled={saving}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={handleSubmit}
              disabled={saving || !driverId || !amount || !incentiveType}
            >
              {saving ? 'Saving...' : incentiveToEdit ? 'Update Draft' : 'Create Draft Incentive'}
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

        <Field label="Driver" required hint="Driver receiving this incentive reward.">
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

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Incentive Date" required hint="Effective calendar date of reward.">
            <Input
              type="date"
              value={incentiveDate}
              onChange={(e) => {
                setIncentiveDate(e.target.value);
                setIsDirty(true);
              }}
            />
          </Field>

          <Field
            label="Linked Trip (Optional)"
            hint="Trip achieved for this reward (if associated)."
          >
            <Select
              value={tripId}
              onChange={(e) => {
                setTripId(e.target.value);
                setIsDirty(true);
              }}
              options={candidateTrips.map((t) => ({
                label: `${t.trip_no} (${t.status.replace(/_/g, ' ')})`,
                value: t.id,
              }))}
              placeholder={
                !driverId
                  ? 'Select driver first...'
                  : candidateTrips.length === 0
                    ? 'No trips for driver'
                    : 'Optional: select trip...'
              }
            />
          </Field>
        </div>

        <div>
          <Field
            label="Incentive Type"
            required
            hint="Type or select a category (free text allowed, e.g. safety, on_time, mileage, attendance, special)."
          >
            <Input
              type="text"
              list="incentive-types-datalist"
              placeholder="e.g. safety, on_time, mileage..."
              value={incentiveType}
              onChange={(e) => {
                setIncentiveType(e.target.value);
                setIsDirty(true);
              }}
            />
            <datalist id="incentive-types-datalist">
              {INCENTIVE_TYPE_SUGGESTIONS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </datalist>
          </Field>

          {/* Quick Suggestion Pills */}
          <div className="flex flex-wrap gap-1.5 mt-2">
            <span className="text-[11px] text-slate-400 py-0.5">Quick picks:</span>
            {INCENTIVE_TYPE_SUGGESTIONS.map((s) => (
              <button
                key={s.value}
                type="button"
                onClick={() => {
                  setIncentiveType(s.value);
                  setIsDirty(true);
                }}
                className={`text-[11px] px-2 py-0.5 rounded-full border transition-colors ${
                  incentiveType.toLowerCase() === s.value.toLowerCase()
                    ? 'bg-brand-50 border-brand-300 text-brand-700 font-semibold'
                    : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100'
                }`}
              >
                {s.value}
              </button>
            ))}
          </div>
        </div>

        <Field label={`Incentive Amount (${currencyCode})`} required hint="Total incentive reward amount.">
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
