import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  costsApi,
  type ExpenseCategory,
  type ExpensePolicy,
} from '@/lib/costsApi';
import { extractFieldErrors } from '@/lib/errorUtils';
import { formatCurrency } from '@/lib/format';
import { getAppSettings } from '@/lib/settings';

const APPLIES_TO_CHOICES = [
  { label: 'Trip', value: 'trip' },
  { label: 'Driver', value: 'driver' },
  { label: 'Vehicle', value: 'vehicle' },
];

const LIMIT_BASIS_CHOICES = [
  { label: 'Per Transaction', value: 'per_transaction' },
  { label: 'Per Day', value: 'per_day' },
  { label: 'Per Trip', value: 'per_trip' },
];

const STATUS_CHOICES = [
  { label: 'Active', value: 'active' },
  { label: 'Inactive', value: 'inactive' },
];

export function ExpensePoliciesTab() {
  const { can, user } = useAuth();
  const toast = useToast();
  const { currencyCode } = getAppSettings();
  const [policies, setPolicies] = useState<ExpensePolicy[]>([]);
  const [categories, setCategories] = useState<ExpenseCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('all');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingPolicy, setEditingPolicy] = useState<ExpensePolicy | null>(null);
  const [categoryId, setCategoryId] = useState('');
  const [appliesTo, setAppliesTo] = useState<'trip' | 'driver' | 'vehicle'>('trip');
  const [limitAmount, setLimitAmount] = useState('');
  const [limitBasis, setLimitBasis] = useState<'per_transaction' | 'per_day' | 'per_trip'>('per_transaction');
  const [unusualThreshold, setUnusualThreshold] = useState('');
  const [status, setStatus] = useState<'active' | 'inactive'>('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canRead = can('expenses:read');
  const canEdit = can('expenses:reconcile');

  const loadData = () => {
    if (!canRead) return;
    setLoading(true);
    Promise.all([
      costsApi.expensePolicies.list(),
      costsApi.expenseCategories.list(),
    ])
      .then(([polRes, catRes]) => {
        const polItems = Array.isArray(polRes)
          ? polRes
          : (polRes as { results?: ExpensePolicy[] }).results ?? [];
        const catItems = Array.isArray(catRes)
          ? catRes
          : (catRes as { results?: ExpenseCategory[] }).results ?? [];
        setPolicies(polItems);
        setCategories(catItems);
      })
      .catch((err) => {
        toast({
          type: 'error',
          title: 'Failed to load expense policies',
          description: err instanceof Error ? err.message : undefined,
        });
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, [canRead]);

  const openAdd = () => {
    setEditingPolicy(null);
    const defaultCatId = categories[0]?.id || '';
    setCategoryId(defaultCatId);
    setAppliesTo('trip');
    setLimitAmount('');
    setLimitBasis('per_transaction');
    setUnusualThreshold('');
    setStatus('active');
    setInitialSnapshot(
      JSON.stringify({
        categoryId: defaultCatId,
        appliesTo: 'trip',
        limitAmount: '',
        limitBasis: 'per_transaction',
        unusualThreshold: '',
        status: 'active',
      })
    );
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (pol: ExpensePolicy) => {
    setEditingPolicy(pol);
    setCategoryId(pol.expense_category);
    setAppliesTo(pol.applies_to);
    setLimitAmount(pol.limit_amount != null ? String(pol.limit_amount) : '');
    setLimitBasis(pol.limit_basis || 'per_transaction');
    setUnusualThreshold(
      pol.unusual_amount_threshold != null ? String(pol.unusual_amount_threshold) : ''
    );
    setStatus(pol.status as 'active' | 'inactive');
    setInitialSnapshot(
      JSON.stringify({
        categoryId: pol.expense_category,
        appliesTo: pol.applies_to,
        limitAmount: pol.limit_amount != null ? String(pol.limit_amount) : '',
        limitBasis: pol.limit_basis,
        unusualThreshold:
          pol.unusual_amount_threshold != null ? String(pol.unusual_amount_threshold) : '',
        status: pol.status,
      })
    );
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return (
      JSON.stringify({
        categoryId,
        appliesTo,
        limitAmount,
        limitBasis,
        unusualThreshold,
        status,
      }) !== initialSnapshot
    );
  }, [
    categoryId,
    appliesTo,
    limitAmount,
    limitBasis,
    unusualThreshold,
    status,
    initialSnapshot,
  ]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    if (!categoryId) newErrors.expense_category = 'Category is required';

    const parsedLimit = limitAmount.trim() ? parseFloat(limitAmount) : null;
    const parsedUnusual = unusualThreshold.trim() ? parseFloat(unusualThreshold) : null;

    if (parsedLimit == null && parsedUnusual == null) {
      newErrors.limit_amount =
        'At least one of Hard Limit or Unusual Amount Threshold must be specified';
    }

    if (parsedLimit != null && (isNaN(parsedLimit) || parsedLimit <= 0)) {
      newErrors.limit_amount = 'Limit amount must be greater than 0';
    }

    if (parsedUnusual != null && (isNaN(parsedUnusual) || parsedUnusual <= 0)) {
      newErrors.unusual_amount_threshold = 'Unusual threshold must be greater than 0';
    }

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const companyId = user?.companies?.[0]?.id;

    try {
      const payload = {
        company: companyId || '',
        expense_category: categoryId,
        applies_to: appliesTo,
        limit_amount: parsedLimit != null ? String(parsedLimit) : null,
        limit_basis: limitBasis,
        unusual_amount_threshold: parsedUnusual != null ? String(parsedUnusual) : null,
        status,
      };

      if (editingPolicy) {
        await costsApi.expensePolicies.update(editingPolicy.id, payload);
        toast({ type: 'success', title: 'Expense policy updated' });
      } else {
        await costsApi.expensePolicies.create(payload);
        toast({ type: 'success', title: 'Expense policy created' });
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
          title: 'Could not save expense policy',
          description: err instanceof Error ? err.message : undefined,
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const categoryMap = useMemo(() => {
    const map = new Map<string, ExpenseCategory>();
    categories.forEach((c) => map.set(c.id, c));
    return map;
  }, [categories]);

  const filteredPolicies = useMemo(() => {
    return policies.filter((p) => {
      if (categoryFilter === 'all') return true;
      return p.expense_category === categoryFilter;
    });
  }, [policies, categoryFilter]);

  const columns: Column<ExpensePolicy>[] = [
    {
      key: 'expense_category',
      header: 'Category',
      render: (p) => {
        const cat = categoryMap.get(p.expense_category);
        return (
          <div>
            <span className="font-semibold text-slate-800">{cat?.name ?? p.expense_category}</span>
            {cat && <span className="ml-2 font-mono text-xs text-slate-400">({cat.code})</span>}
          </div>
        );
      },
    },
    {
      key: 'applies_to',
      header: 'Applies To',
      render: (p) => (
        <Badge tone="neutral">
          {p.applies_to.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'limit_amount',
      header: 'Hard Limit',
      render: (p) =>
        p.limit_amount != null ? (
          <span className="font-mono text-xs font-semibold text-red-600">
            {formatCurrency(Number(p.limit_amount))}
          </span>
        ) : (
          <span className="text-xs text-slate-400">None</span>
        ),
    },
    {
      key: 'limit_basis',
      header: 'Limit Basis',
      render: (p) => (
        <span className="text-xs text-slate-600 capitalize">
          {(p.limit_basis || 'per_transaction').replace('_', ' ')}
        </span>
      ),
    },
    {
      key: 'unusual_amount_threshold',
      header: 'Unusual Threshold',
      render: (p) =>
        p.unusual_amount_threshold != null ? (
          <span className="font-mono text-xs font-semibold text-amber-600">
            {formatCurrency(Number(p.unusual_amount_threshold))}
          </span>
        ) : (
          <span className="text-xs text-slate-400">None</span>
        ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (p) => (
        <Badge tone={p.status === 'active' ? 'success' : 'neutral'}>
          {(p.status || 'active').toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (p) =>
        canEdit ? (
          <Button size="xs" variant="ghost" icon={Edit2} onClick={() => openEdit(p)}>
            Edit
          </Button>
        ) : null,
    },
  ];

  if (!canRead) {
    return (
      <div className="py-8 text-center text-sm text-slate-500">
        You do not have permission to view expense policies.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Expense Policies</h3>
          <p className="text-xs text-slate-500">
            Define compliance spending limits and anomaly thresholds per category.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Policy
          </Button>
        )}
      </div>

      <Toolbar>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">Category:</span>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 focus:border-brand-500 focus:outline-none"
          >
            <option value="all">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} - {c.name}
              </option>
            ))}
          </select>
        </div>
      </Toolbar>

      <DataTable<ExpensePolicy>
        columns={columns}
        data={filteredPolicies}
        keyField={(p) => p.id}
        loading={loading}
        emptyTitle="No expense policies configured"
        emptyDescription="Add spending limits or anomaly thresholds to enforce policy control."
      />

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        title={editingPolicy ? 'Edit Expense Policy' : 'Add Expense Policy'}
        subtitle="Configure spending limits, basis, and anomaly thresholds."
        dirty={isDirty}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={handleCancel}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={handleSubmit}
              loading={submitting}
              disabled={!canEdit}
            >
              {editingPolicy ? 'Save Changes' : 'Create Policy'}
            </Button>
          </div>
        }
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Expense Category" error={errors.expense_category} required>
            <Select
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              options={categories.map((c) => ({
                label: `${c.code} — ${c.name}`,
                value: c.id,
              }))}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Applies To">
              <Select
                value={appliesTo}
                onChange={(e) =>
                  setAppliesTo(e.target.value as 'trip' | 'driver' | 'vehicle')
                }
                options={APPLIES_TO_CHOICES}
              />
            </Field>

            <Field label="Limit Basis">
              <Select
                value={limitBasis}
                onChange={(e) =>
                  setLimitBasis(
                    e.target.value as 'per_transaction' | 'per_day' | 'per_trip'
                  )
                }
                options={LIMIT_BASIS_CHOICES}
              />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field
              label={`Hard Limit (${currencyCode})`}
              error={errors.limit_amount}
              hint="Exceeding flags expense_above_limit"
            >
              <Input
                type="number"
                step="0.01"
                min="0"
                value={limitAmount}
                onChange={(e) => setLimitAmount(e.target.value)}
                placeholder="e.g. 500.00"
              />
            </Field>

            <Field
              label={`Unusual Threshold (${currencyCode})`}
              error={errors.unusual_amount_threshold}
              hint="Exceeding flags expense_unusual_amount"
            >
              <Input
                type="number"
                step="0.01"
                min="0"
                value={unusualThreshold}
                onChange={(e) => setUnusualThreshold(e.target.value)}
                placeholder="e.g. 350.00"
              />
            </Field>
          </div>

          <Field label="Status">
            <Select
              value={status}
              onChange={(e) => setStatus(e.target.value as 'active' | 'inactive')}
              options={STATUS_CHOICES}
            />
          </Field>
        </form>
      </Modal>
    </div>
  );
}
