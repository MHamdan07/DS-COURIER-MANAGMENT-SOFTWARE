import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { getCompanyToday } from '@/lib/format';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import {
  masterdataApi,
  type RateCard,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

interface RateCardModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (card: RateCard) => void;
  contractId: string;
  existingCards?: RateCard[];
}

export function RateCardModal({ open, onClose, onSaved, contractId, existingCards = [] }: RateCardModalProps) {
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const [validFrom, setValidFrom] = useState('');
  const [validTo, setValidTo] = useState('');

  const [initialSnapshot, setInitialSnapshot] = useState('');

  useEffect(() => {
    if (!open) return;
    const today = getCompanyToday();
    setValidFrom(today);
    setValidTo('');
    setErrors({});
    setInitialSnapshot(JSON.stringify({ validFrom: today, validTo: '' }));
  }, [open]);

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({ validFrom, validTo });
    return current !== initialSnapshot;
  }, [validFrom, validTo, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!validFrom) {
      setErrors({ valid_from: 'Valid from date is required' });
      return;
    }

    if (existingCards.some((rc) => rc.valid_from === validFrom)) {
      setErrors({ valid_from: 'A rate card with this effective start date already exists for this contract.' });
      return;
    }

    setSubmitting(true);
    setErrors({});

    try {
      const saved = await masterdataApi.rateCards.create({
        contract: contractId,
        valid_from: validFrom,
        valid_to: validTo || null,
      });
      toast({ type: 'success', title: 'Rate card created' });
      onSaved(saved);
      onClose();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({ type: 'error', title: 'Could not create rate card', description: err instanceof Error ? err.message : '' });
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
      title="Create New Rate Card"
      subtitle="Define pricing tariffs and charge schedules for this agreement."
      size="sm"
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Valid From" required error={errors.valid_from}>
          <Input
            type="date"
            value={validFrom}
            onChange={(e) => setValidFrom(e.target.value)}
            error={!!errors.valid_from}
          />
        </Field>

        <Field label="Valid To (Optional)" error={errors.valid_to}>
          <Input
            type="date"
            value={validTo}
            onChange={(e) => setValidTo(e.target.value)}
          />
        </Field>

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button type="submit" loading={submitting}>
            Create Rate Card
          </Button>
        </div>
      </form>
    </Modal>
  );
}
