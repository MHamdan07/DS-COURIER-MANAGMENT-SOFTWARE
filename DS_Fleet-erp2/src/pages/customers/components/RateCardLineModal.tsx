import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import {
  masterdataApi,
  extractResults,
  type RateCardLine,
  type VehicleType,
  type Route,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';
import { useAuth } from '@/lib/auth';
import { useSettings } from '@/lib/settings';
import { NewRouteModal } from '@/pages/rrr/components/NewRouteModal';

interface RateCardLineModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (line: RateCardLine) => void;
  rateCardId: string;
  line?: RateCardLine | null;
}

export function RateCardLineModal({
  open,
  onClose,
  onSaved,
  rateCardId,
  line,
}: RateCardLineModalProps) {
  const toast = useToast();
  const { user, can } = useAuth();
  const { currency: currencyCode } = useSettings();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);
  const [showNewRoute, setShowNewRoute] = useState(false);

  const [chargeType, setChargeType] = useState('freight');
  const [vehicleTypeId, setVehicleTypeId] = useState('');
  const [routeId, setRouteId] = useState('');
  const [unit, setUnit] = useState('per_trip');
  const [rate, setRate] = useState('');

  const [initialSnapshot, setInitialSnapshot] = useState('');

  useEffect(() => {
    if (!open) return;

    void masterdataApi.vehicleTypes.list().then((res) => {
      const vts = extractResults(res);
      setVehicleTypes(vts);
      if (!line && vts.length > 0 && !vehicleTypeId) {
        setVehicleTypeId(vts[0].id);
      }
    });

    void masterdataApi.routes.list({ page_size: 100 }).then((res) => {
      setRoutes(extractResults(res));
    });

    const initChargeType = (line?.charge_type as string) || 'freight';
    const initVehicleTypeId = line?.vehicle_type || '';
    const initRouteId = line?.route || '';
    const initUnit = (line?.unit as string) || 'per_trip';
    const initRate = line?.rate || '';

    setChargeType(initChargeType);
    setVehicleTypeId(initVehicleTypeId);
    setRouteId(initRouteId);
    setUnit(initUnit);
    setRate(initRate);
    setErrors({});

    setInitialSnapshot(
      JSON.stringify({
        chargeType: initChargeType,
        vehicleTypeId: initVehicleTypeId,
        routeId: initRouteId,
        unit: initUnit,
        rate: initRate,
      })
    );
  }, [open, line]);

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({
      chargeType,
      vehicleTypeId,
      routeId,
      unit,
      rate,
    });
    return current !== initialSnapshot;
  }, [chargeType, vehicleTypeId, routeId, unit, rate, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    if (!vehicleTypeId) newErrors.vehicle_type = 'Vehicle type is required';
    if (!rate || isNaN(parseFloat(rate)) || parseFloat(rate) < 0) {
      newErrors.rate = 'Valid rate amount is required';
    }

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      rate_card: rateCardId,
      charge_type: chargeType as any,
      vehicle_type: vehicleTypeId,
      route: routeId || null,
      unit: unit as any,
      rate: rate.trim(),
    };

    try {
      let saved: RateCardLine;
      if (line) {
        saved = await masterdataApi.rateCardLines.update(line.id, payload);
        toast({ type: 'success', title: 'Rate line updated' });
      } else {
        saved = await masterdataApi.rateCardLines.create(payload);
        toast({ type: 'success', title: 'Rate line added to tariff' });
      }
      onSaved(saved);
      onClose();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: line ? 'Could not update rate line' : 'Could not add rate line',
          description: err instanceof Error ? err.message : 'Action failed',
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={handleCancel}
      dirty={isDirty}
      title={line ? 'Edit Tariff Rate Line' : 'Add Tariff Rate Line'}
      subtitle="Configure billing charges by vehicle category, route, and unit metric."
      size="md"
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Charge Type" required error={errors.charge_type}>
            <Select
              value={chargeType}
              onChange={(e) => setChargeType(e.target.value)}
              options={[
                { label: 'Freight (Transport)', value: 'freight' },
                { label: 'Parking', value: 'parking' },
                { label: 'Rental', value: 'rental' },
                { label: 'Other', value: 'other' },
              ]}
            />
          </Field>
          <Field label="Vehicle Type" required error={errors.vehicle_type}>
            <Select
              value={vehicleTypeId}
              onChange={(e) => setVehicleTypeId(e.target.value)}
              options={vehicleTypes.map((t) => ({ label: `${t.name} (${t.code})`, value: t.id }))}
              placeholder="Select vehicle type"
            />
          </Field>
        </div>

        <Field label="Route (Optional — blank for universal)" error={errors.route}>
          <div className="space-y-1">
            <Select
              value={routeId}
              onChange={(e) => setRouteId(e.target.value)}
              options={[
                { label: 'All Routes (Flat standard charge)', value: '' },
                ...routes.map((r) => ({
                  label: `${r.route_code}: ${r.origin_name} → ${r.destination_name}`,
                  value: r.id,
                })),
              ]}
            />
            {can('locations:write') && (
              <button
                type="button"
                className="flex items-center gap-1 text-[11px] font-medium text-brand-700 hover:text-brand-900"
                onClick={() => setShowNewRoute(true)}
              >
                + New route
              </button>
            )}
          </div>
        </Field>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Charging Unit" required error={errors.unit}>
            <Select
              value={unit}
              onChange={(e) => setUnit(e.target.value)}
              options={[
                { label: 'Per Trip (Fixed)', value: 'per_trip' },
                { label: 'Per Day', value: 'per_day' },
                { label: 'Per Month', value: 'per_month' },
              ]}
            />
          </Field>
          <Field label={`Rate Amount (${currencyCode})`} required error={errors.rate}>
            <Input
              type="number"
              step="any"
              value={rate}
              onChange={(e) => setRate(e.target.value)}
              placeholder="e.g. 1500.00"
              error={!!errors.rate}
            />
          </Field>
        </div>

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button type="submit" loading={submitting}>
            {line ? 'Save Changes' : 'Add Rate Line'}
          </Button>
        </div>
      </form>

      <NewRouteModal
        open={showNewRoute}
        companyId={user?.companies?.[0]?.id || ''}
        onClose={() => setShowNewRoute(false)}
        onCreated={(newRoute) => {
          setRoutes((prev) => [...prev, newRoute]);
          setRouteId(newRoute.id);
        }}
      />
    </Modal>
  );
}
