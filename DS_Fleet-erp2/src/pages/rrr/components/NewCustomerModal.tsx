import { useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { masterdataApi } from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';
import { getAppSettings } from '@/lib/settings';
import type { RrrCustomer } from '../rrrApi';

export function NewCustomerModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (customer: RrrCustomer) => void }) {
  const { user } = useAuth();
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setErrors({});
    const fd = new FormData(e.currentTarget);
    const body = Object.fromEntries([...fd.entries()].filter(([, v]) => v !== ''));
    try {
      const companyId = user?.companies[0]?.id || '';
      const hasFinance = user?.roles?.includes('super_admin') || user?.permissions?.includes('customers:finance_fields');
      const created = await masterdataApi.customers.create({
        company: companyId,
        customer_code: `CUST-${Date.now().toString().slice(-4)}`,
        name: String(body.name),
        credit_limit: hasFinance ? '0' : null,
        payment_terms_days: hasFinance ? 30 : null,
        currency: getAppSettings().currencyCode || 'PKR',
        status: (hasFinance ? 'active' : 'pending_finance_review') as any,
      });

      if (body.contactName) {
        try {
          await masterdataApi.customerContacts.create({
            customer: created.id,
            name: String(body.contactName),
            phone: body.contactPhone ? String(body.contactPhone) : null,
            email: body.contactEmail ? String(body.contactEmail) : null,
            contact_role: 'operations',
          });
        } catch {
          // Non-blocking contact creation
        }
      }

      toast({ type: 'success', title: 'Customer added', description: created.name });
      onCreated({
        id: created.id,
        name: created.name,
        industry: body.industry ? String(body.industry) : null,
        city: body.city ? String(body.city) : null,
        contactName: body.contactName ? String(body.contactName) : null,
        contractType: body.contractType ? String(body.contractType) : null,
      });
      onClose();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({ type: 'error', title: 'Could not add customer', description: err instanceof Error ? err.message : undefined });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="New customer" subtitle="Saved to the real customer list — reusable on future RRRs." size="sm">
      <form id="new-customer-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        <Field label="Company name" required error={errors.name}>
          <Input name="name" required error={!!errors.name} />
        </Field>
        <Field label="Industry" error={errors.industry}>
          <Input name="industry" />
        </Field>
        <Field label="City" error={errors.city}>
          <Input name="city" />
        </Field>
        <Field label="Contact name" error={errors.contactName}>
          <Input name="contactName" />
        </Field>
        <Field label="Contact phone" error={errors.contactPhone}>
          <Input name="contactPhone" placeholder="+92 300 1234567" />
        </Field>
        <Field label="Contact email" error={errors.contactEmail}>
          <Input name="contactEmail" type="email" />
        </Field>
        <Field label="Contract type">
          <Select name="contractType" options={[{ label: 'Service Agreement', value: 'service_agreement' }, { label: 'Per Trip Agreement', value: 'per_trip' }, { label: 'Rental Agreement', value: 'rental' }]} placeholder="Select contract type..." />
        </Field>
      </form>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" type="button" onClick={onClose}>Cancel</Button>
        <Button form="new-customer-form" type="submit" loading={submitting}>Add customer</Button>
      </div>
    </Modal>
  );
}
