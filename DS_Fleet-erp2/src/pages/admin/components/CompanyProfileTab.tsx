import { useEffect, useState, type FormEvent } from 'react';
import { Save } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Field, FieldGroup, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { adminApi, extractResults, type Company } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

export function CompanyProfileTab() {
  const toast = useToast();
  const { currentCompany, refresh, can } = useAuth();
  const [company, setCompany] = useState<Company | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  // Form states
  const [name, setName] = useState('');
  const [taxRegNo, setTaxRegNo] = useState('');
  const [ntn, setNtn] = useState('');
  const [strn, setStrn] = useState('');
  const [startMonth, setStartMonth] = useState('1');
  const [bankName, setBankName] = useState('');
  const [bankAccountTitle, setBankAccountTitle] = useState('');
  const [bankAccountNo, setBankAccountNo] = useState('');
  const [bankIban, setBankIban] = useState('');

  useEffect(() => {
    setLoading(true);
    adminApi.companies
      .list()
      .then((res) => {
        const list = extractResults(res);
        const comp =
          (currentCompany?.id ? list.find((c) => c.id === currentCompany.id) : null) ||
          (currentCompany?.code ? list.find((c) => c.code === currentCompany.code) : null) ||
          list[0] ||
          null;
        if (comp) {
          setCompany(comp);
          setName(comp.name || '');
          setTaxRegNo(comp.tax_registration_no || '');
          setNtn(comp.ntn || '');
          setStrn(comp.strn || '');
          setStartMonth(String(comp.fiscal_year_start_month || 1));
          setBankName(comp.bank_name || '');
          setBankAccountTitle(comp.bank_account_title || '');
          setBankAccountNo(comp.bank_account_no || '');
          setBankIban(comp.bank_iban || '');
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [currentCompany?.id, currentCompany?.code]);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    if (!company) return;
    setSaving(true);
    try {
      const updated = await adminApi.companies.update(company.id, {
        name,
        tax_registration_no: taxRegNo || null,
        ntn: ntn || null,
        strn: strn || null,
        fiscal_year_start_month: parseInt(startMonth, 10),
        bank_name: bankName || null,
        bank_account_title: bankAccountTitle || null,
        bank_account_no: bankAccountNo || null,
        bank_iban: bankIban || null,
      });
      setCompany(updated);
      try {
        if (refresh) {
          await refresh();
        }
      } catch {
        // silent refresh error
      }
      toast({
        type: 'success',
        title: 'Company Profile Updated',
        description: 'Organization settings have been saved successfully.',
      });
    } catch (err) {
      toast({
        type: 'error',
        title: 'Save Failed',
        description: err instanceof ApiError ? err.message : 'Could not update company profile.',
      });
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4 py-8 text-center text-sm text-slate-500">
        Loading organization profile...
      </div>
    );
  }

  return (
    <form onSubmit={handleSave} className="space-y-6">
      <FieldGroup
        title="Company Profile"
        description="Master organization settings used across financial and operational documents."
      >
        <Field label="Company Code">
          <Input value={company?.code || '—'} disabled />
        </Field>

        <Field label="Company Legal Name" required>
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            disabled={!can('platform:write')}
            placeholder="e.g. Momentum Logistics LLC"
          />
        </Field>

        <Field label="National Tax Number (NTN)" hint="7 digits + 1 check digit (e.g. 1234567-8)">
          <Input
            value={ntn}
            onChange={(e) => setNtn(e.target.value)}
            disabled={!can('platform:write')}
            placeholder="e.g. 1234567-8"
          />
        </Field>

        <Field label="Sales Tax Registration No (STRN)" hint="13-digit sales tax registration number">
          <Input
            value={strn}
            onChange={(e) => setStrn(e.target.value)}
            disabled={!can('platform:write')}
            placeholder="e.g. 1234567890123"
          />
        </Field>

        <Field label="Fiscal Year Start Month">
          <Select
            value={startMonth}
            onChange={(e) => setStartMonth(e.target.value)}
            disabled={!can('platform:write')}
            options={[
              { label: 'January (Calendar Year)', value: '1' },
              { label: 'April', value: '4' },
              { label: 'July', value: '7' },
              { label: 'October', value: '10' },
            ]}
          />
        </Field>

        <Field label="Base Functional Currency">
          <Input value={company?.base_currency_code || 'PKR'} disabled />
        </Field>

        <Field label="Account Status">
          <Input value={company?.status ? company.status.toUpperCase() : 'ACTIVE'} disabled />
        </Field>
      </FieldGroup>

      <FieldGroup
        title="Bank Remittance Details"
        description="Optional bank details displayed on printed customer sales tax invoices."
      >
        <Field label="Bank Name" hint="Official name of the commercial bank">
          <Input
            value={bankName}
            onChange={(e) => setBankName(e.target.value)}
            disabled={!can('platform:write')}
            placeholder="e.g. Habib Bank Limited (HBL) or Meezan Bank"
          />
        </Field>

        <Field label="Account Title" hint="Title of account for remittance">
          <Input
            value={bankAccountTitle}
            onChange={(e) => setBankAccountTitle(e.target.value)}
            disabled={!can('platform:write')}
            placeholder="e.g. Momentum Logistics (Pvt) Ltd"
          />
        </Field>

        <Field label="Account Number" hint="Bank account number">
          <Input
            value={bankAccountNo}
            onChange={(e) => setBankAccountNo(e.target.value)}
            disabled={!can('platform:write')}
            placeholder="e.g. 00427900123403"
          />
        </Field>

        <Field label="IBAN" hint="24-character International Bank Account Number">
          <Input
            value={bankIban}
            onChange={(e) => setBankIban(e.target.value)}
            disabled={!can('platform:write')}
            placeholder="e.g. PK36HABB0000427900123403"
          />
        </Field>
      </FieldGroup>

      {can('platform:write') && (
        <div className="flex justify-end border-t border-slate-100 pt-4">
          <Button variant="primary" type="submit" icon={Save} loading={saving}>
            Save Company Profile
          </Button>
        </div>
      )}
    </form>
  );
}
