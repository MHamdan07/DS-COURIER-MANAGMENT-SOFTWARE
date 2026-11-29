import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import {
  masterdataApi,
  type CustomerContact,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

interface ContactModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (c: CustomerContact) => void;
  customerId: string;
  contact?: CustomerContact | null;
}

export function ContactModal({ open, onClose, onSaved, customerId, contact }: ContactModalProps) {
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const [name, setName] = useState('');
  const [role, setRole] = useState<'operations' | 'billing' | 'management' | 'other'>('operations');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');

  const [initialSnapshot, setInitialSnapshot] = useState('');

  useEffect(() => {
    if (!open) return;
    const initName = contact?.name || '';
    const initRole = (contact?.contact_role as any) || 'operations';
    const initPhone = contact?.phone || '';
    const initEmail = contact?.email || '';

    setName(initName);
    setRole(initRole);
    setPhone(initPhone);
    setEmail(initEmail);
    setErrors({});

    setInitialSnapshot(
      JSON.stringify({
        name: initName,
        role: initRole,
        phone: initPhone,
        email: initEmail,
      })
    );
  }, [open, contact]);

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({ name, role, phone, email });
    return current !== initialSnapshot;
  }, [name, role, phone, email, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!name.trim()) {
      setErrors({ name: 'Contact name is required' });
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      customer: customerId,
      name: name.trim(),
      contact_role: role,
      phone: phone.trim() || null,
      email: email.trim() || null,
    };

    try {
      let saved: CustomerContact;
      if (contact) {
        saved = await masterdataApi.customerContacts.update(contact.id, payload);
        toast({ type: 'success', title: 'Contact updated', description: saved.name });
      } else {
        saved = await masterdataApi.customerContacts.create(payload);
        toast({ type: 'success', title: 'Contact added', description: saved.name });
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
          title: contact ? 'Could not update contact' : 'Could not add contact',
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
      title={contact ? 'Edit Contact Person' : 'Add Contact Person'}
      subtitle="Authorized representative for operations, logistics or billing."
      size="sm"
    >
      <form id="contact-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        <Field label="Full Name" required error={errors.name}>
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Sarah Jenkins"
            error={!!errors.name}
          />
        </Field>

        <Field label="Role / Department" required error={errors.contact_role}>
          <Select
            value={role}
            onChange={(e) => setRole(e.target.value as any)}
            options={[
              { label: 'Operations & Logistics', value: 'operations' },
              { label: 'Finance & Billing', value: 'billing' },
              { label: 'Executive / Management', value: 'management' },
              { label: 'Other', value: 'other' },
            ]}
          />
        </Field>

        <Field label="Phone Number" error={errors.phone}>
          <Input
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+92 321 9876543"
          />
        </Field>

        <Field label="Email Address" error={errors.email}>
          <Input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="s.jenkins@customer.com"
          />
        </Field>

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button form="contact-form" type="submit" loading={submitting}>
            {contact ? 'Save Contact' : 'Add Contact'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
