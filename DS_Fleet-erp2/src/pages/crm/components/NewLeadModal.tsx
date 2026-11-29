import { useState, useEffect, type FormEvent } from 'react';
import { AlertCircle, CheckCircle2 } from 'lucide-react';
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
  type DuplicateCheckResult,
} from '../types';

export function NewLeadModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const toast = useToast();
  const { user, can } = useAuth();
  const { currencyCode } = getAppSettings();
  const canManageAll = can('crm:manage_all');
  const { branches, defaultBranchId } = useBranches();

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
  const [selectedServices, setSelectedServices] = useState<string[]>(['FTL']);
  const [expectedLanes, setExpectedLanes] = useState('');
  const [estMonthlyTrips, setEstMonthlyTrips] = useState('');
  const [estMonthlyValue, setEstMonthlyValue] = useState('');
  const [source, setSource] = useState('Referral');
  const [temperature, setTemperature] = useState('Warm');
  const [notes, setNotes] = useState('');

  // Dropdown options
  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);
  const [users, setUsers] = useState<Array<{ id: string; name: string }>>([]);

  // Duplicate Check
  const [duplicateWarning, setDuplicateWarning] = useState<DuplicateCheckResult | null>(null);
  const [checkingDuplicates, setCheckingDuplicates] = useState(false);

  useEffect(() => {
    if (!open) {
      setCompanyName('');
      setContactPerson('');
      setPhone('');
      setEmail('');
      setBranchId('');
      setVehicleTypeId('');
      setOwnerId('');
      setIndustry('FMCG');
      setSelectedServices(['FTL']);
      setExpectedLanes('');
      setEstMonthlyTrips('');
      setEstMonthlyValue('');
      setSource('Referral');
      setTemperature('Warm');
      setNotes('');
      setDuplicateWarning(null);
      setErrors({});
      return;
    }

    // Set initial branch
    setBranchId(defaultBranchId || branches[0]?.id || '');
    if (user?.id) {
      setOwnerId(user.id);
    }

    // Fetch masterdata
    masterdataApi.vehicleTypes
      .list()
      .then((res) => {
        setVehicleTypes(extractResults(res));
      })
      .catch(() => {});

    crmApi
      .getUsers()
      .then((items) => {
        setUsers(items);
      })
      .catch(() => {});
  }, [open, defaultBranchId, branches, user?.id]);

  // Debounced duplicate check
  useEffect(() => {
    if (!open) return;
    const trimmedName = companyName.trim();
    const trimmedEmail = email.trim();
    const trimmedPhone = phone.trim();

    if (!trimmedName && !trimmedEmail && !trimmedPhone) {
      setDuplicateWarning(null);
      return;
    }

    const timer = setTimeout(async () => {
      setCheckingDuplicates(true);
      try {
        const res = await crmApi.checkDuplicates({
          company_name: trimmedName || undefined,
          email: trimmedEmail || undefined,
          phone: trimmedPhone || undefined,
        });
        if (res.has_duplicates) {
          setDuplicateWarning(res);
        } else {
          setDuplicateWarning(null);
        }
      } catch {
        // silent fail on duplicate check
      } finally {
        setCheckingDuplicates(false);
      }
    }, 500);

    return () => clearTimeout(timer);
  }, [companyName, email, phone, open]);

  const toggleService = (svc: string) => {
    setSelectedServices((prev) =>
      prev.includes(svc) ? prev.filter((s) => s !== svc) : [...prev, svc]
    );
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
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

    const payload: Record<string, unknown> = {
      company_name: companyName.trim(),
      contact_person: contactPerson.trim(),
      phone: phone.trim() || null,
      email: email.trim() || null,
      branch: branchId,
      vehicle_type: vehicleTypeId || null,
      owner_id: ownerId || user?.id || null,
      industry,
      service_interest: selectedServices,
      expected_lanes: expectedLanes.trim(),
      est_monthly_trips: estMonthlyTrips ? parseInt(estMonthlyTrips, 10) : null,
      est_monthly_value: estMonthlyValue ? estMonthlyValue : null,
      source,
      temperature,
      notes: notes.trim(),
    };

    try {
      const res = await crmApi.createLead(payload);
      toast({
        type: 'success',
        title: 'Lead created successfully',
        description: `Lead Reference: ${res.lead_no}`,
      });
      onCreated();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.details) {
        setErrors(err.details);
      } else {
        toast({
          type: 'error',
          title: 'Could not create lead',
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
      title="Create Commercial Lead"
      subtitle="Register a prospective logistics shipper or freight account."
      size="lg"
    >
      <form id="new-lead-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        {/* Duplicate Warning Alert */}
        {checkingDuplicates && (
          <p className="text-[11px] text-slate-400 italic">Checking for duplicates against customers and leads...</p>
        )}
        {duplicateWarning && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/90 p-3.5 text-xs text-amber-900 shadow-xs">
            <div className="flex items-start gap-2">
              <AlertCircle size={16} className="mt-0.5 shrink-0 text-amber-600" />
              <div>
                <p className="font-semibold text-amber-950">Potential Duplicate Matches Detected</p>
                {duplicateWarning.customer_matches.length > 0 && (
                  <p className="mt-1 text-amber-800">
                    Matches existing ERP customer(s):{' '}
                    <strong>
                      {duplicateWarning.customer_matches.map((c) => `${c.name} (${c.customer_code})`).join(', ')}
                    </strong>
                  </p>
                )}
                {duplicateWarning.lead_matches.length > 0 && (
                  <p className="mt-1 text-amber-800">
                    Matches existing lead(s):{' '}
                    <strong>
                      {duplicateWarning.lead_matches.map((l) => `${l.company_name} (${l.lead_no})`).join(', ')}
                    </strong>
                  </p>
                )}
              </div>
            </div>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Company Name" required error={errors.company_name}>
            <Input
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="e.g. Gulf Trading & Logistics LLC"
              required
              error={!!errors.company_name}
            />
          </Field>

          <Field label="Contact Person" required error={errors.contact_person}>
            <Input
              value={contactPerson}
              onChange={(e) => setContactPerson(e.target.value)}
              placeholder="e.g. Ahmed Al Mansoori"
              required
              error={!!errors.contact_person}
            />
          </Field>

          <Field label="Operating Branch" required error={errors.branch}>
            <Select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              options={[
                { label: 'Select Branch...', value: '' },
                ...branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id })),
              ]}
              required
            />
          </Field>

          <Field label="Lead Owner">
            <Select
              value={ownerId || user?.id || ''}
              onChange={(e) => setOwnerId(e.target.value)}
              disabled={!canManageAll}
              options={
                users.length > 0
                  ? users.map((u) => ({ label: u.name, value: u.id }))
                  : [{ label: user?.name || 'Self', value: user?.id || '' }]
              }
            />
          </Field>

          <Field label="Phone Number" error={errors.phone || errors.contact} hint="At least phone or email required">
            <Input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="e.g. +92 300 1234567"
              error={!!errors.phone || !!errors.contact}
            />
          </Field>

          <Field label="Email Address" error={errors.email || errors.contact}>
            <Input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="e.g. logistics@company.pk"
              error={!!errors.email || !!errors.contact}
            />
          </Field>

          <Field label="Vehicle Type">
            <Select
              value={vehicleTypeId}
              onChange={(e) => setVehicleTypeId(e.target.value)}
              options={[
                { label: 'Select Vehicle Type (Optional)...', value: '' },
                ...vehicleTypes.map((vt) => ({ label: `${vt.name} (${vt.code})`, value: vt.id })),
              ]}
            />
          </Field>

          <Field label="Industry Sector">
            <Select
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              options={LEAD_INDUSTRIES.map((ind) => ({ label: ind, value: ind }))}
            />
          </Field>

          <Field label="Lead Source">
            <Select
              value={source}
              onChange={(e) => setSource(e.target.value)}
              options={LEAD_SOURCES.map((src) => ({ label: src, value: src }))}
            />
          </Field>

          <Field label="Lead Temperature">
            <Select
              value={temperature}
              onChange={(e) => setTemperature(e.target.value)}
              options={LEAD_TEMPERATURES.map((t) => ({ label: t, value: t }))}
            />
          </Field>

          <Field label="Expected Lanes / Corridors">
            <Input
              value={expectedLanes}
              onChange={(e) => setExpectedLanes(e.target.value)}
              placeholder="e.g. Jebel Ali Port → Al Quoz Industrial"
            />
          </Field>

          <Field label="Est. Monthly Trips">
            <Input
              type="number"
              min="0"
              value={estMonthlyTrips}
              onChange={(e) => setEstMonthlyTrips(e.target.value)}
              placeholder="e.g. 30"
            />
          </Field>

          <Field label={`Est. Monthly Value (${currencyCode})`}>
            <Input
              type="number"
              min="0"
              step="0.01"
              value={estMonthlyValue}
              onChange={(e) => setEstMonthlyValue(e.target.value)}
              placeholder="e.g. 50000.00"
            />
          </Field>
        </div>

        {/* Service Interest Multi-Select */}
        <div>
          <label className="mb-1.5 block text-xs font-semibold text-slate-700">Service Interest</label>
          <div className="flex flex-wrap gap-2">
            {SERVICE_INTERESTS.map((svc) => {
              const active = selectedServices.includes(svc);
              return (
                <button
                  type="button"
                  key={svc}
                  onClick={() => toggleService(svc)}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? 'border-brand-600 bg-brand-50 text-brand-900 font-semibold'
                      : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {active && <CheckCircle2 size={13} className="text-brand-600" />}
                  {svc}
                </button>
              );
            })}
          </div>
        </div>

        <Field label="Notes & Commercial Requirements">
          <Textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Special cargo handling, temperature controlled reefer requirements, payment terms expected..."
            rows={3}
          />
        </Field>
      </form>

      <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-4">
        <Button variant="secondary" onClick={onClose} type="button">
          Cancel
        </Button>
        <Button form="new-lead-form" type="submit" loading={submitting}>
          Create Lead
        </Button>
      </div>
    </Modal>
  );
}
