import { useEffect, useState } from 'react';
import { Navigation } from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import {
  masterdataApi,
  extractResults,
  type Location,
  type Route,
} from '@/lib/masterdataApi';
import { extractFieldErrors, getErrorMessage } from '@/lib/errorUtils';

export interface NewRouteModalProps {
  open: boolean;
  companyId: string;
  locations?: Location[];
  onClose: () => void;
  onCreated: (route: Route) => void;
}

export function NewRouteModal({
  open,
  companyId,
  locations: initialLocations,
  onClose,
  onCreated,
}: NewRouteModalProps) {
  const toast = useToast();
  const [locations, setLocations] = useState<Location[]>(initialLocations || []);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [originId, setOriginId] = useState('');
  const [destId, setDestId] = useState('');
  const [stdKm, setStdKm] = useState('');
  const [stdHours, setStdHours] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (initialLocations && initialLocations.length > 0) {
      setLocations(initialLocations);
    } else if (open) {
      void masterdataApi.locations.list({ page_size: 200 }).then((res) => {
        setLocations(extractResults(res));
      });
    }
  }, [open, initialLocations]);

  useEffect(() => {
    if (open) {
      setCode(`RT-${Math.floor(100 + Math.random() * 900)}`);
      setName('');
      setOriginId(locations[0]?.id || '');
      setDestId('');
      setStdKm('');
      setStdHours('');
      setErrors({});
    }
  }, [open, locations]);

  const isDirty = name !== '' || stdKm !== '';

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!code.trim()) errs.route_code = 'Code is required';
    if (!name.trim()) errs.name = 'Name is required';
    if (!originId) errs.origin_location = 'Origin is required';
    if (!destId) errs.destination_location = 'Destination is required';
    if (originId && destId && originId === destId) {
      errs.destination_location = 'Destination must differ from origin';
    }
    if (Object.keys(errs).length) {
      setErrors(errs);
      return;
    }

    setSubmitting(true);
    try {
      const route = await masterdataApi.routes.create({
        company: companyId,
        route_code: code.trim(),
        name: name.trim(),
        origin_location: originId,
        destination_location: destId,
        standard_distance_km: stdKm || null,
        standard_duration_hours: stdHours || null,
      });
      toast({ type: 'success', title: 'Route created' });
      onCreated(route);
      onClose();
    } catch (err) {
      const fe = extractFieldErrors(err);
      if (Object.keys(fe).length) setErrors(fe);
      else toast({ type: 'error', title: 'Failed to create route', description: getErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  }

  function handleClose() {
    if (isDirty && !window.confirm('Discard new route?')) return;
    onClose();
  }

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="New Route"
      size="sm"
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={handleClose} disabled={submitting}>
            Cancel
          </Button>
          <Button
            variant="primary"
            icon={Navigation}
            onClick={handleSave as any}
            disabled={submitting}
          >
            {submitting ? 'Saving...' : 'Create Route'}
          </Button>
        </div>
      }
    >
      <form onSubmit={handleSave} className="space-y-4 py-1">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Route Code" required error={errors.route_code}>
            <Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="RT-001" />
          </Field>
          <Field label="Route Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Nairobi – Mombasa"
              autoFocus
            />
          </Field>
        </div>
        <Field label="Origin Location" required error={errors.origin_location}>
          <Select
            value={originId}
            onChange={(e) => setOriginId(e.target.value)}
            options={[
              { label: 'Select origin...', value: '' },
              ...locations.map((l) => ({ label: l.name, value: l.id })),
            ]}
          />
        </Field>
        <Field label="Destination Location" required error={errors.destination_location}>
          <Select
            value={destId}
            onChange={(e) => setDestId(e.target.value)}
            options={[
              { label: 'Select destination...', value: '' },
              ...locations.map((l) => ({ label: l.name, value: l.id })),
            ]}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Distance (km)">
            <Input
              type="number"
              min="0"
              value={stdKm}
              onChange={(e) => setStdKm(e.target.value)}
              placeholder="e.g. 480"
            />
          </Field>
          <Field label="Duration (hours)">
            <Input
              type="number"
              min="0"
              value={stdHours}
              onChange={(e) => setStdHours(e.target.value)}
              placeholder="e.g. 8"
            />
          </Field>
        </div>
      </form>
    </Modal>
  );
}
