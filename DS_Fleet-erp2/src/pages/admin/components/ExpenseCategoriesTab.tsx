import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, CheckCircle2, XCircle } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { costsApi, type ExpenseCategory } from '@/lib/costsApi';
import { extractFieldErrors } from '@/lib/errorUtils';

const STATUS_CHOICES = [
  { label: 'Active', value: 'active' },
  { label: 'Inactive', value: 'inactive' },
];

const PL_BUCKET_CHOICES = [
  { label: 'Other', value: 'other' },
  { label: 'Fuel', value: 'fuel' },
  { label: 'Tolls', value: 'tolls' },
  { label: 'Driver', value: 'driver' },
  { label: 'Maintenance', value: 'maintenance' },
  { label: 'Tyres', value: 'tyres' },
];

export function ExpenseCategoriesTab() {
  const { can, user } = useAuth();
  const toast = useToast();
  const [categories, setCategories] = useState<ExpenseCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCategory, setEditingCategory] = useState<ExpenseCategory | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [plBucket, setPlBucket] = useState<'fuel' | 'tolls' | 'driver' | 'maintenance' | 'tyres' | 'other'>('other');
  const [requiresReceipt, setRequiresReceipt] = useState(true);
  const [isApprovedCategory, setIsApprovedCategory] = useState(true);
  const [status, setStatus] = useState<'active' | 'inactive'>('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canRead = can('expenses:read');
  const canEdit = can('expenses:reconcile');

  const loadData = () => {
    if (!canRead) return;
    setLoading(true);
    costsApi.expenseCategories
      .list()
      .then((res) => {
        const items = Array.isArray(res) ? res : (res as { results?: ExpenseCategory[] }).results ?? [];
        setCategories(items);
      })
      .catch((err) => {
        toast({
          type: 'error',
          title: 'Failed to load expense categories',
          description: err instanceof Error ? err.message : undefined,
        });
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, [canRead]);

  const openAdd = () => {
    setEditingCategory(null);
    setCode('');
    setName('');
    setPlBucket('other');
    setRequiresReceipt(true);
    setIsApprovedCategory(true);
    setStatus('active');
    setInitialSnapshot(
      JSON.stringify({
        code: '',
        name: '',
        plBucket: 'other',
        requiresReceipt: true,
        isApprovedCategory: true,
        status: 'active',
      })
    );
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (cat: ExpenseCategory) => {
    setEditingCategory(cat);
    setCode(cat.code);
    setName(cat.name);
    setPlBucket((cat.pl_bucket as any) || 'other');
    setRequiresReceipt(cat.requires_receipt ?? true);
    setIsApprovedCategory(cat.is_approved_category ?? true);
    setStatus((cat.status as 'active' | 'inactive') || 'active');
    setInitialSnapshot(
      JSON.stringify({
        code: cat.code,
        name: cat.name,
        plBucket: (cat.pl_bucket as any) || 'other',
        requiresReceipt: cat.requires_receipt ?? true,
        isApprovedCategory: cat.is_approved_category ?? true,
        status: cat.status || 'active',
      })
    );
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return (
      JSON.stringify({
        code,
        name,
        plBucket,
        requiresReceipt,
        isApprovedCategory,
        status,
      }) !== initialSnapshot
    );
  }, [code, name, plBucket, requiresReceipt, isApprovedCategory, status, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!code.trim()) newErrors.code = 'Category code is required';
    if (!name.trim()) newErrors.name = 'Category name is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const companyId = user?.companies?.[0]?.id;

    try {
      if (editingCategory) {
        await costsApi.expenseCategories.update(editingCategory.id, {
          code: code.trim().toUpperCase(),
          name: name.trim(),
          pl_bucket: plBucket,
          requires_receipt: requiresReceipt,
          is_approved_category: isApprovedCategory,
          status,
        } as any);
        toast({ type: 'success', title: 'Expense category updated' });
      } else {
        await costsApi.expenseCategories.create({
          company: companyId || '',
          code: code.trim().toUpperCase(),
          name: name.trim(),
          pl_bucket: plBucket,
          requires_receipt: requiresReceipt,
          is_approved_category: isApprovedCategory,
          status,
        } as any);
        toast({ type: 'success', title: 'Expense category created' });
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
          title: 'Could not save expense category',
          description: err instanceof Error ? err.message : undefined,
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const filteredCategories = useMemo(() => {
    return categories.filter((c) => {
      const matchesSearch =
        !search ||
        c.code.toLowerCase().includes(search.toLowerCase()) ||
        c.name.toLowerCase().includes(search.toLowerCase());
      const matchesStatus = statusFilter === 'all' || c.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [categories, search, statusFilter]);

  const columns: Column<ExpenseCategory>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (c) => <span className="font-mono text-xs font-semibold text-slate-800">{c.code}</span>,
    },
    {
      key: 'name',
      header: 'Category Name',
      render: (c) => <span className="font-medium text-slate-900">{c.name}</span>,
    },
    {
      key: 'pl_bucket',
      header: 'P&L Bucket',
      render: (c) => (
        <span className="capitalize text-xs font-medium text-slate-700 bg-slate-100 rounded px-2 py-0.5">
          {c.pl_bucket || 'other'}
        </span>
      ),
    },
    {
      key: 'requires_receipt',
      header: 'Receipt Req.',
      render: (c) =>
        c.requires_receipt ? (
          <Badge tone="warning">Required</Badge>
        ) : (
          <Badge tone="neutral">Optional</Badge>
        ),
    },
    {
      key: 'is_approved_category',
      header: 'Policy Status',
      render: (c) =>
        c.is_approved_category ? (
          <Badge tone="success"><CheckCircle2 size={12} className="inline mr-1" />Approved</Badge>
        ) : (
          <Badge tone="danger"><XCircle size={12} className="inline mr-1" />Unapproved</Badge>
        ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (c) => (
        <Badge tone={c.status === 'active' ? 'success' : 'neutral'}>
          {(c.status || 'active').toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (c) =>
        canEdit ? (
          <Button size="xs" variant="ghost" icon={Edit2} onClick={() => openEdit(c)}>
            Edit
          </Button>
        ) : null,
    },
  ];

  if (!canRead) {
    return (
      <div className="py-8 text-center text-sm text-slate-500">
        You do not have permission to view expense categories.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Expense Categories</h3>
          <p className="text-xs text-slate-500">
            Define corporate expense classifications, receipt rules, and compliance status.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Category
          </Button>
        )}
      </div>

      <Toolbar>
        <div className="flex-1">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search categories..."
          />
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">Status:</span>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 focus:border-brand-500 focus:outline-none"
          >
            <option value="all">All</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
        </div>
      </Toolbar>

      <DataTable<ExpenseCategory>
        columns={columns}
        data={filteredCategories}
        keyField={(c) => c.id}
        loading={loading}
        emptyTitle="No expense categories found"
        emptyDescription="Create your first expense category using the button above."
      />

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        title={editingCategory ? 'Edit Expense Category' : 'Add Expense Category'}
        subtitle="Configure category code, naming, receipt mandate, and approval state."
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
              {editingCategory ? 'Save Changes' : 'Create Category'}
            </Button>
          </div>
        }
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Category Code" error={errors.code} required>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. TOLL, HOTEL, REPAIR"
              className="uppercase font-mono"
            />
          </Field>

          <Field label="Category Name" error={errors.name} required>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Motorway & Highway Tolls"
            />
          </Field>

          <Field label="P&L Bucket (Vehicle P&L)">
            <Select
              value={plBucket}
              onChange={(e) => setPlBucket(e.target.value as any)}
              options={PL_BUCKET_CHOICES}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Receipt Mandate">
              <Select
                value={requiresReceipt ? 'true' : 'false'}
                onChange={(e) => setRequiresReceipt(e.target.value === 'true')}
                options={[
                  { label: 'Receipt Required', value: 'true' },
                  { label: 'Receipt Optional', value: 'false' },
                ]}
              />
            </Field>

            <Field label="Policy Approval">
              <Select
                value={isApprovedCategory ? 'true' : 'false'}
                onChange={(e) => setIsApprovedCategory(e.target.value === 'true')}
                options={[
                  { label: 'Approved Category', value: 'true' },
                  { label: 'Unapproved (Raises Flag)', value: 'false' },
                ]}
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
