import { useState, useEffect, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import { masterdataApi, extractResults, type VehicleType } from '@/lib/masterdataApi';
import { crmApi } from '../crmApi';
import { getAppSettings } from '@/lib/settings';
import { ApiError } from '@/lib/apiClient';
import {
  LEAD_INDUSTRIES,
  SERVICE_INTERESTS,
  LEAD_SOURCES,
  LEAD_TEMPERATURES,
  type LeadDetail,
} from '../types';

export function EditLeadModal({
  open,
  onClose,
  lead,
  onUpdated,
}: {
  open: boolean;
  onClose: () => void;
  lead: LeadDetail;
  onUpdated: () => void;
}) {
  const toast = useToast();
  const { can } = useAuth();
  const { currencyCode } = getAppSettings();
  const canManageAll = can('crm:manage_all');
  const { branches } = useBranches();

  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  // Form State
  const [companyName, setCompanyName] = useState('');
  const [contactPerson, setContactPerson] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [branchId, setBranchId] = useState('');
  const [vehicleTypeId, setVehicleTypeId] = useState('');
  const [ownerId, setOwnerId] = useState('');
  const [industry, setIndustry] = useState('FMCG');
  const [selectedServices, setSelectedServices] = useState<string[]>([]);
  const [expectedLanes, setExpectedLanes] = useState('');
  const [estMonthlyTrips, setEstMonthlyTrips] = useState('');
  const [estMonthlyValue, setEstMonthlyValue] = useState('');
  const [source, setSource] = useState('Referral');
  const [temperature, setTemperature] = useState('Warm');
  const [notes, setNotes] = useState('');

  // Dropdown options
  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);
  const [users, setUsers] = useState<Array<{ id: string; name: string }>>([]);

  useEffect(() => {
    if (!open || !lead) return;

    const tripsVal = lead.est_monthly_trips ?? (lead as any).estimated_monthly_trips;
    const valueVal = lead.est_monthly_value ?? (lead as any).estimated_deal_value;
    const lanesVal = lead.expected_lanes ?? (lead as any).lanes ?? '';
    const contactVal = lead.contact_person || (lead as any).contact_name || '';
    const vtVal = lead.vehicle_type || (lead as any).vehicle_type_id || '';
    const branchVal = lead.branch || (lead as any).branch_id || '';
    const ownerVal = lead.owner || (lead as any).owner_id || '';

    setCompanyName(lead.company_name || '');
    setContactPerson(contactVal);
    setPhone(lead.phone || '');
    setEmail(lead.email || '');
    setBranchId(branchVal);
    setVehicleTypeId(vtVal);
    setOwnerId(ownerVal);
    setIndustry(lead.industry || 'FMCG');
    setSelectedServices(lead.service_interest || []);
    setExpectedLanes(lanesVal);
    setEstMonthlyTrips(tripsVal !== null && tripsVal !== undefined ? String(tripsVal) : '');
    setEstMonthlyValue(valueVal !== null && valueVal !== undefined ? String(valueVal) : '');
    setSource(lead.source || 'Referral');
    setTemperature(lead.temperature || 'Warm');
    setNotes(lead.notes || '');
    setErrors({});

    masterdataApi.vehicleTypes
      .list()
      .then((res) => {
        setVehicleTypes(extractResults(res));
      })
      .catch(() => {});

    if (canManageAll) {
      crmApi
        .getUsers(ownerVal || undefined)
        .then((items) => {
          const hasOwner = ownerVal && items.some((u) => u.id === ownerVal);
          if (ownerVal && !hasOwner) {
            setUsers([
              { id: ownerVal, name: lead.owner_name ? `${lead.owner_name} (Current)` : 'Current Owner' },
              ...items,
            ]);
          } else {
            setUsers(items);
          }
        })
        .catch(() => {});
    }
  }, [open, lead, canManageAll]);

  const toggleService = (svc: string) => {
    setSelectedServices((prev) =>
      prev.includes(svc) ? prev.filter((s) => s !== svc) : [...prev, svc]
    );
  };

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrors({});

    if (!companyName.trim()) {
      setErrors((prev) => ({ ...prev, company_name: 'Company name is required' }));
      setSubmitting(false);
      return;
    }
    if (!contactPerson.trim()) {
      setErrors((prev) => ({ ...prev, contact_person: 'Contact person is required' }));
      setSubmitting(false);
      return;
    }
    if (!phone.trim() && !email.trim()) {
      setErrors((prev) => ({
        ...prev,
        contact: 'At least one contact method (phone or email) is required',
      }));
      setSubmitting(false);
      return;
    }
    if (!branchId) {
      setErrors((prev) => ({ ...prev, branch: 'Operating branch is required' }));
      setSubmitting(false);
      return;
    }

    const initialTrips = lead.est_monthly_trips ?? (lead as any).estimated_monthly_trips;
    const initialTripsStr = initialTrips !== null && initialTrips !== undefined ? String(initialTrips) : '';
    const initialValue = lead.est_monthly_value ?? (lead as any).estimated_deal_value;
    const initialValueStr = initialValue !== null && initialValue !== undefined ? String(initialValue) : '';
    const initialContact = lead.contact_person || (lead as any).contact_name || '';
    const initialLanes = lead.expected_lanes || (lead as any).lanes || '';
    const initialVt = lead.vehicle_type || (lead as any).vehicle_type_id || '';
    const initialBranch = lead.branch || (lead as any).branch_id || '';
    const initialOwner = lead.owner || (lead as any).owner_id || '';

    // Only include fields that were actually modified by the user to prevent nulling unchanged fields
    const payload: Record<string, unknown> = {};

    if (companyName.trim() !== (lead.company_name || '')) {
      payload.company_name = companyName.trim();
    }
    if (contactPerson.trim() !== initialContact) {
      payload.contact_person = contactPerson.trim();
    }
    if (phone.trim() !== (lead.phone || '')) {
      payload.phone = phone.trim() || null;
    }
    if (email.trim() !== (lead.email || '')) {
      payload.email = email.trim() || null;
    }
    if (branchId !== initialBranch) {
      payload.branch_id = branchId;
    }
    if (vehicleTypeId !== initialVt) {
      payload.vehicle_type_id = vehicleTypeId || null;
    }
    if (industry !== (lead.industry || 'FMCG')) {
      payload.industry = industry;
    }
    if (JSON.stringify(selectedServices) !== JSON.stringify(lead.service_interest || [])) {
      payload.service_interest = selectedServices;
    }
    if (expectedLanes.trim() !== initialLanes) {
      payload.expected_lanes = expectedLanes.trim();
    }
    if (estMonthlyTrips.trim() !== initialTripsStr) {
      payload.est_monthly_trips = estMonthlyTrips.trim() ? parseInt(estMonthlyTrips.trim(), 10) : null;
    }
    if (estMonthlyValue.trim() !== initialValueStr) {
      payload.est_monthly_value = estMonthlyValue.trim() || null;
    }
    if (source !== (lead.source || 'Referral')) {
      payload.source = source;
    }
    if (temperature !== (lead.temperature || 'Warm')) {
      payload.temperature = temperature;
    }
    if (notes.trim() !== (lead.notes || '')) {
      payload.notes = notes.trim();
    }

    // Only include owner_id if user has crm:manage_all AND owner was explicitly changed
    if (canManageAll && ownerId !== initialOwner) {
      payload.owner_id = ownerId || null;
    }

    if (Object.keys(payload).length === 0) {
      toast({
        type: 'info',
        title: 'No changes detected',
        description: 'Lead details are already up to date.',
      });
      setSubmitting(false);
      onClose();
      return;
    }

    try {
      await crmApi.updateLead(lead.id, payload);
      toast({
        type: 'success',
        title: 'Lead updated successfully',
        description: `Changes saved for ${lead.lead_no}`,
      });
      onUpdated();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.details) {
        setErrors(err.details);
      } else {
        toast({
          type: 'error',
          title: 'Could not update lead',
          description: err instanceof ApiError ? err.message : 'An error occurred.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Edit Lead — ${lead.lead_no}`}
      subtitle="Modify commercial profile, vehicle preferences, and contact details."
      size="xl"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {errors.contact && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800">
            {errors.contact}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Company Name" required error={errors.company_name}>
            <Input
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="e.g. Al Noor Foodstuff LLC"
              required
            />
          </Field>

          <Field label="Contact Person" required error={errors.contact_person}>
            <Input
              value={contactPerson}
              onChange={(e) => setContactPerson(e.target.value)}
              placeholder="e.g. Tariq Mansoor"
              required
            />
          </Field>

          <Field label="Phone" error={errors.phone}>
            <Input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+92 300 1234567"
            />
          </Field>

          <Field label="Email" error={errors.email}>
            <Input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="contact@company.pk"
            />
          </Field>

          <Field label="Industry Sector" required>
            <Select
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              options={LEAD_INDUSTRIES.map((ind) => ({ label: ind, value: ind }))}
            />
          </Field>

          <Field label="Lead Source" required>
            <Select
              value={source}
              onChange={(e) => setSource(e.target.value)}
              options={LEAD_SOURCES.map((s) => ({ label: s, value: s }))}
            />
          </Field>

          <Field label="Lead Temperature" required>
            <Select
              value={temperature}
              onChange={(e) => setTemperature(e.target.value)}
              options={LEAD_TEMPERATURES.map((t) => ({ label: t, value: t }))}
            />
          </Field>

          <Field label="Operating Branch" required error={errors.branch}>
            <Select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              options={[
                { label: 'Select Operating Branch...', value: '' },
                ...branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id })),
              ]}
            />
          </Field>
        </div>

        {/* Services & Corridor */}
        <div className="border-t border-slate-100 pt-3">
          <label className="mb-1.5 block text-xs font-semibold text-slate-700">
            Services of Interest
          </label>
          <div className="flex flex-wrap gap-2">
            {SERVICE_INTERESTS.map((svc) => {
              const active = selectedServices.includes(svc);
              return (
                <button
                  key={svc}
                  type="button"
                  onClick={() => toggleService(svc)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? 'border-brand-600 bg-brand-50 text-brand-700'
                      : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                  }`}
                >
                  {svc}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Expected Lanes / Corridors">
            <Input
              value={expectedLanes}
              onChange={(e) => setExpectedLanes(e.target.value)}
              placeholder="e.g. Karachi to Lahore, Port Qasim to Faisalabad"
            />
          </Field>

          <Field label="Preferred Vehicle Type">
            <Select
              value={vehicleTypeId}
              onChange={(e) => setVehicleTypeId(e.target.value)}
              options={[
                { label: 'None / Any', value: '' },
                ...vehicleTypes.map((v) => ({ label: v.name, value: v.id })),
              ]}
            />
          </Field>

          <Field label="Estimated Monthly Trips">
            <Input
              type="number"
              min="0"
              value={estMonthlyTrips}
              onChange={(e) => setEstMonthlyTrips(e.target.value)}
              placeholder="e.g. 25"
            />
          </Field>

          <Field label={`Estimated Monthly Revenue (${currencyCode})`}>
            <Input
              type="number"
              step="0.01"
              min="0"
              value={estMonthlyValue}
              onChange={(e) => setEstMonthlyValue(e.target.value)}
              placeholder="e.g. 75000"
            />
          </Field>
        </div>

        {/* Ownership */}
        {canManageAll && (
          <div className="border-t border-slate-100 pt-3">
            <Field label="Assigned Account Owner" hint="Reassignable by Sales Manager / Super Admin only">
              <Select
                value={ownerId}
                onChange={(e) => setOwnerId(e.target.value)}
                options={[
                  { label: 'Unassigned', value: '' },
                  ...users.map((u) => ({ label: u.name, value: u.id })),
                ]}
              />
            </Field>
          </div>
        )}

        <Field label="Commercial Notes">
          <Textarea
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Commercial scope, customer requirements, SLA notes..."
          />
        </Field>

        <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
          <Button variant="secondary" type="button" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" loading={submitting}>
            Save Changes
          </Button>
        </div>
      </form>
    </Modal>
  );
}
