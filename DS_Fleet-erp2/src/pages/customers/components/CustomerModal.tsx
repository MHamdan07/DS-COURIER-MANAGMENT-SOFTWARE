import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import {
  masterdataApi,
  type Customer,
} from '@/lib/masterdataApi';
import {
  adminApi,
  extractResults,
  type Currency,
  type TaxCode,
} from '@/lib/adminApi';
import { getCompanyToday } from '@/lib/format';
import { extractFieldErrors } from '@/lib/errorUtils';

import { useSettings } from '@/lib/settings';

interface CustomerModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (c: Customer) => void;
  customer?: Customer | null;
  initialValues?: Partial<{
    name?: string;
    customer_code?: string;
    tax_registration_no?: string;
    ntn?: string;
    strn?: string;
    cnic?: string;
    credit_limit?: string;
    owner_branch?: string;
    payment_terms_days?: number;
    billing_cycle?: string;
    currency?: string;
    default_tax_code?: string;
    status?: string;
  }>;
}

export function CustomerModal({ open, onClose, onSaved, customer, initialValues }: CustomerModalProps) {
  const { user, can } = useAuth();
  const { currency: currencyCode } = useSettings();
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const canFinanceFields = can('customers:finance_fields') || can('customers:write');

  const companyId = user?.companies?.[0]?.id || '';
  const { branches, defaultBranchId } = useBranches(companyId);

  const [currencies, setCurrencies] = useState<Currency[]>([]);
  const [taxCodes, setTaxCodes] = useState<TaxCode[]>([]);

  const [name, setName] = useState('');
  const [customerCode, setCustomerCode] = useState('');
  const [trn, setTrn] = useState('');
  const [ntn, setNtn] = useState('');
  const [strn, setStrn] = useState('');
  const [cnic, setCnic] = useState('');
  const [creditLimit, setCreditLimit] = useState('');
  const [branchId, setBranchId] = useState('');
  const [paymentTerms, setPaymentTerms] = useState(30);
  const [billingCycle, setBillingCycle] = useState('per_trip');
  const [currency, setCurrency] = useState('');
  const [defaultTaxCode, setDefaultTaxCode] = useState('');
  const [status, setStatus] = useState('active');

  const [initialSnapshot, setInitialSnapshot] = useState('');

  useEffect(() => {
    if (!open) return;

    // Load available currencies and tax codes
    void Promise.all([
      adminApi.currencies.list(),
      adminApi.taxCodes.list(),
    ]).then(([curRes, tcRes]) => {
      const curList = extractResults(curRes);
      setCurrencies(curList);

      const today = getCompanyToday();
      const validTcs = extractResults(tcRes).filter((tc) => {
        if (tc.status !== 'active') return false;
        if (tc.valid_from && tc.valid_from > today) return false;
        if (tc.valid_to && tc.valid_to < today) return false;
        return true;
      });
      setTaxCodes(validTcs);

      // If creating new customer and no currency set, default to PKR or first currency
      if (!customer) {
        const pkr = curList.find((c) => c.code === 'PKR') || curList[0];
        if (pkr) {
          setCurrency((prev) => prev || pkr.id);
        }
      }
    }).catch(() => {});

    const initName = customer?.name || initialValues?.name || '';
    const initCustomerCode = customer?.customer_code || initialValues?.customer_code || '';
    const initTrn = customer?.tax_registration_no || initialValues?.tax_registration_no || '';
    const initNtn = customer?.ntn || initialValues?.ntn || '';
    const initStrn = customer?.strn || initialValues?.strn || '';
    const initCnic = customer?.cnic || initialValues?.cnic || '';
    const initCreditLimit = customer?.credit_limit || initialValues?.credit_limit || '';
    const initBranchId = customer?.owner_branch || initialValues?.owner_branch || branchId || defaultBranchId;
    const initPaymentTerms = (customer as any)?.payment_terms_days ?? initialValues?.payment_terms_days ?? 30;
    const initBillingCycle = (customer as any)?.billing_cycle || initialValues?.billing_cycle || 'per_trip';
    const initCurrency = typeof (customer as any)?.currency === 'object' ? (customer as any)?.currency?.id || '' : (customer as any)?.currency || initialValues?.currency || '';
    const initTaxCode = typeof (customer as any)?.default_tax_code === 'object' ? (customer as any)?.default_tax_code?.id || '' : (customer as any)?.default_tax_code || initialValues?.default_tax_code || '';
    const initStatus = customer?.status || initialValues?.status || 'active';

    setName(initName);
    setCustomerCode(initCustomerCode);
    setTrn(initTrn);
    setNtn(initNtn);
    setStrn(initStrn);
    setCnic(initCnic);
    setCreditLimit(initCreditLimit);
    if (initBranchId) setBranchId(initBranchId);
    setPaymentTerms(initPaymentTerms);
    setBillingCycle(initBillingCycle);
    setCurrency(initCurrency);
    setDefaultTaxCode(initTaxCode);
    setStatus(initStatus);
    setErrors({});

    setInitialSnapshot(
      JSON.stringify({
        name: initName,
        customerCode: initCustomerCode,
        trn: initTrn,
        ntn: initNtn,
        strn: initStrn,
        cnic: initCnic,
        creditLimit: initCreditLimit,
        branchId: initBranchId,
        paymentTerms: initPaymentTerms,
        billingCycle: initBillingCycle,
        currency: initCurrency,
        defaultTaxCode: initTaxCode,
        status: initStatus,
      })
    );
  }, [open, customer, user, defaultBranchId]);

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({
      name,
      customerCode,
      trn,
      ntn,
      strn,
      cnic,
      creditLimit,
      branchId,
      paymentTerms,
      billingCycle,
      currency,
      defaultTaxCode,
      status,
    });
    return current !== initialSnapshot;
  }, [
    name,
    customerCode,
    trn,
    ntn,
    strn,
    cnic,
    creditLimit,
    branchId,
    paymentTerms,
    billingCycle,
    currency,
    defaultTaxCode,
    status,
    initialSnapshot,
  ]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    if (!name.trim()) newErrors.name = 'Customer name is required';
    if (!customerCode.trim()) newErrors.customer_code = 'Customer code is required';
    const effectiveCompany = companyId || user?.companies[0]?.id;
    if (!effectiveCompany) newErrors.company = 'Company is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      company: effectiveCompany,
      name: name.trim(),
      customer_code: customerCode.trim(),
      tax_registration_no: canFinanceFields ? (strn.trim() || ntn.trim() || trn.trim() || null) : null,
      ntn: canFinanceFields ? (ntn.trim() || null) : null,
      strn: canFinanceFields ? (strn.trim() || null) : null,
      cnic: canFinanceFields ? (cnic.trim() || null) : null,
      owner_branch: branchId || null,
      ...(canFinanceFields
        ? {
            credit_limit: creditLimit ? creditLimit.trim() : null,
            payment_terms_days: Number(paymentTerms) || 30,
            billing_cycle: billingCycle,
            currency: currency || null,
            default_tax_code: defaultTaxCode || null,
            status,
          }
        : {
            credit_limit: null,
            payment_terms_days: null,
            billing_cycle: 'per_trip',
            currency: currency || null,
            default_tax_code: null,
            status: customer ? customer.status : 'pending_finance_review',
          }),
    };

    try {
      let saved: Customer;
      if (customer) {
        saved = await masterdataApi.customers.update(customer.id, payload as any);
        toast({ type: 'success', title: 'Customer updated', description: saved.name });
      } else {
        saved = await masterdataApi.customers.create(payload as any);
        toast({ type: 'success', title: 'Customer registered', description: saved.name });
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
          title: customer ? 'Could not update customer' : 'Could not add customer',
          description: err instanceof Error ? err.message : 'Please check your inputs.',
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
      title={customer ? `Edit Customer — ${customer.name}` : 'New Customer'}
      subtitle={customer ? 'Update corporate account and billing terms.' : 'Onboard a corporate account or shipper.'}
      size="md"
    >
      <form id="customer-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Customer / Account Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Packages Limited"
              error={!!errors.name}
            />
          </Field>
          <Field label="Customer Code" required error={errors.customer_code}>
            <Input
              value={customerCode}
              onChange={(e) => setCustomerCode(e.target.value)}
              placeholder="e.g. CUST-1040"
              error={!!errors.customer_code}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="NTN (e.g. 1234567-8)" error={errors.ntn}>
            <Input
              value={ntn}
              onChange={(e) => setNtn(e.target.value)}
              placeholder="1234567-8"
            />
          </Field>
          <Field label="STRN (13 digits)" error={errors.strn}>
            <Input
              value={strn}
              onChange={(e) => setStrn(e.target.value)}
              placeholder="13-digit STRN"
            />
          </Field>
          <Field label="CNIC (Optional)" error={errors.cnic}>
            <Input
              value={cnic}
              onChange={(e) => setCnic(e.target.value)}
              placeholder="12345-1234567-1"
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 gap-4">
          <Field label="Owner Branch (Scope)" error={errors.owner_branch}>
            <Select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              options={[
                { label: 'Company-wide (All Branches)', value: '' },
                ...branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id })),
              ]}
            />
          </Field>
        </div>

        {canFinanceFields ? (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label={`Credit Limit (${currencyCode})`} error={errors.credit_limit}>
                <Input
                  type="number"
                  step="any"
                  value={creditLimit}
                  onChange={(e) => setCreditLimit(e.target.value)}
                  placeholder="e.g. 100000"
                />
              </Field>
              <Field label="Currency" error={errors.currency}>
                <Select
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  options={[
                    { label: 'Select currency...', value: '' },
                    ...currencies.map((c) => ({ label: `${c.code} — ${c.name}`, value: c.id })),
                  ]}
                />
              </Field>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Payment Terms (Days)" error={errors.payment_terms_days}>
                <Input
                  type="number"
                  min="0"
                  value={paymentTerms}
                  onChange={(e) => setPaymentTerms(Number(e.target.value))}
                  placeholder="e.g. 30"
                />
              </Field>
              <Field label="Billing Cycle" error={errors.billing_cycle}>
                <Select
                  value={billingCycle}
                  onChange={(e) => setBillingCycle(e.target.value)}
                  options={[
                    { label: 'Per Trip', value: 'per_trip' },
                    { label: 'Monthly', value: 'monthly' },
                  ]}
                />
              </Field>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Default Tax Code (Valid Today)" error={errors.default_tax_code}>
                <Select
                  value={defaultTaxCode}
                  onChange={(e) => setDefaultTaxCode(e.target.value)}
                  options={[
                    { label: 'No Default Tax Code', value: '' },
                    ...taxCodes.map((tc) => ({
                      label: `${tc.name || tc.code} (${tc.rate_percent}%)`,
                      value: tc.id,
                    })),
                  ]}
                />
              </Field>
              <Field label="Account Status" required error={errors.status}>
                <Select
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  options={[
                    { label: 'Active', value: 'active' },
                    { label: 'Inactive', value: 'inactive' },
                  ]}
                />
              </Field>
            </div>
          </>
        ) : (
          <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800">
            <strong>Finance Review:</strong> Credit limit, payment terms, and tax registration settings will be reviewed and assigned by the Finance department upon registration.
          </div>
        )}

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button form="customer-form" type="submit" loading={submitting}>
            {customer ? 'Save Changes' : 'Create Customer'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
