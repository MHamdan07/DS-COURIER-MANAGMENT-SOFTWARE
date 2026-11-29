import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, FileText } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  type DocumentType,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

const APPLIES_TO_CHOICES = [
  { label: 'Vehicle', value: 'vehicle' },
  { label: 'Driver', value: 'driver' },
  { label: 'Customer', value: 'customer' },
  { label: 'Vendor', value: 'vendor' },
  { label: 'Incident', value: 'incident' },
  { label: 'Contract', value: 'contract' },
];

export function DocumentTypesTab() {
  const { can } = useAuth();
  const toast = useToast();
  const [types, setTypes] = useState<DocumentType[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingType, setEditingType] = useState<DocumentType | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [appliesTo, setAppliesTo] = useState('vehicle');
  const [requiresExpiry, setRequiresExpiry] = useState(true);
  const [alertDays, setAlertDays] = useState('30');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canEdit = can('platform:write');

  const loadData = () => {
    setLoading(true);
    masterdataApi.documentTypes
      .list({ page_size: 200 })
      .then((res) => setTypes(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingType(null);
    setCode('');
    setName('');
    setAppliesTo('vehicle');
    setRequiresExpiry(true);
    setAlertDays('30');
    setInitialSnapshot(JSON.stringify({
      code: '',
      name: '',
      appliesTo: 'vehicle',
      requiresExpiry: true,
      alertDays: '30',
    }));
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (dt: DocumentType) => {
    setEditingType(dt);
    setCode(dt.code);
    setName(dt.name);
    const appTo = dt.applies_to || 'vehicle';
    const reqExp = dt.requires_expiry ?? true;
    const alDays = String(dt.alert_days_before ?? 30);
    setAppliesTo(appTo);
    setRequiresExpiry(reqExp);
    setAlertDays(alDays);
    setInitialSnapshot(JSON.stringify({
      code: dt.code,
      name: dt.name,
      appliesTo: appTo,
      requiresExpiry: reqExp,
      alertDays: alDays,
    }));
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return (
      JSON.stringify({
        code,
        name,
        appliesTo,
        requiresExpiry,
        alertDays,
      }) !== initialSnapshot
    );
  }, [code, name, appliesTo, requiresExpiry, alertDays, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!code.trim()) newErrors.code = 'Code is required';
    if (!name.trim()) newErrors.name = 'Name is required';
    const parsedAlert = parseInt(alertDays, 10);
    if (isNaN(parsedAlert) || parsedAlert < 0) {
      newErrors.alert_days_before = 'Alert days must be a positive number';
    }

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      code: code.trim(),
      name: name.trim(),
      applies_to: appliesTo as 'vehicle' | 'driver' | 'customer' | 'vendor' | 'incident' | 'contract',
      requires_expiry: requiresExpiry,
      alert_days_before: parsedAlert,
    };

    try {
      if (editingType) {
        await masterdataApi.documentTypes.update(editingType.id, payload);
        toast({ type: 'success', title: 'Document type updated' });
      } else {
        await masterdataApi.documentTypes.create(payload);
        toast({ type: 'success', title: 'Document type created' });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: 'Could not save document type',
          description: err instanceof Error ? err.message : undefined,
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = types.filter(
    (t) =>
      t.name.toLowerCase().includes(search.toLowerCase()) ||
      t.code.toLowerCase().includes(search.toLowerCase()) ||
      t.applies_to.toLowerCase().includes(search.toLowerCase()),
  );

  const columns: Column<DocumentType>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (t) => <span className="font-mono text-xs font-semibold text-brand-900">{t.code}</span>,
    },
    {
      key: 'name',
      header: 'Document Name',
      render: (t) => (
        <div className="flex items-center gap-2">
          <FileText size={14} className="text-brand-600" />
          <span className="font-medium text-slate-800">{t.name}</span>
        </div>
      ),
    },
    {
      key: 'applies_to',
      header: 'Applies To',
      render: (t) => <Badge tone="info">{t.applies_to.toUpperCase()}</Badge>,
    },
    {
      key: 'alert_days_before',
      header: 'Alert Threshold',
      render: (t) => (
        <span className="text-xs text-slate-600">
          {t.requires_expiry ? `${t.alert_days_before ?? 30} days prior` : 'No Expiry'}
        </span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (t) =>
        canEdit ? (
          <Button variant="ghost" size="sm" icon={Edit2} onClick={() => openEdit(t)}>
            Edit
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-4 py-2">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-brand-950">Document Types & Expiry Rules</h2>
          <p className="text-xs text-slate-500">
            Configure compliance documents, required renewal triggers, and expiration lead times.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Document Type
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search by code, document name, target entity..."
          className="sm:max-w-xs"
        />
      </Toolbar>

      <DataTable<DocumentType>
        columns={columns}
        data={filtered}
        keyField={(t) => t.id}
        loading={loading}
        emptyTitle="No document types found"
        emptyDescription="Define official certificate and compliance document types."
      />

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        dirty={isDirty}
        title={editingType ? 'Edit Document Type' : 'Add Document Type'}
        subtitle="Manage compliance definitions and automated expiration alert thresholds."
        size="sm"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Document Code" required error={errors.code}>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. VEH_REG"
              disabled={!!editingType}
              error={!!errors.code}
            />
          </Field>

          <Field label="Display Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Vehicle Registration (Excise & Taxation)"
              error={!!errors.name}
            />
          </Field>

          <Field label="Target Entity" required error={errors.applies_to}>
            <Select
              value={appliesTo}
              onChange={(e) => setAppliesTo(e.target.value)}
              options={APPLIES_TO_CHOICES}
            />
          </Field>

          <div className="flex items-center gap-2 pt-1">
            <input
              type="checkbox"
              id="req-expiry-cb"
              checked={requiresExpiry}
              onChange={(e) => setRequiresExpiry(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            <label htmlFor="req-expiry-cb" className="text-xs font-medium text-slate-700">
              Requires Expiration Date
            </label>
          </div>

          {requiresExpiry && (
            <Field
              label="Alert Days Before Expiry"
              required
              hint="System will flag as 'Expiring Soon' within this many days before expiry."
              error={errors.alert_days_before}
            >
              <Input
                type="number"
                min="0"
                value={alertDays}
                onChange={(e) => setAlertDays(e.target.value)}
                error={!!errors.alert_days_before}
              />
            </Field>
          )}

          <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCancel}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              {editingType ? 'Save Changes' : 'Create Type'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
