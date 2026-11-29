import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, CheckCircle2, XCircle, Power } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { maintenanceApi } from '@/lib/maintenanceApi';
import { extractFieldErrors } from '@/lib/errorUtils';

export interface ServiceCategoryItem {
  id: string;
  code: string;
  name: string;
  is_active?: boolean;
  created_at?: string;
  updated_at?: string;
}

export function ServiceCategoriesTab() {
  const { can } = useAuth();
  const toast = useToast();
  const [categories, setCategories] = useState<ServiceCategoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCategory, setEditingCategory] = useState<ServiceCategoryItem | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [isActive, setIsActive] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canManage = can('maintenance:write') || can('platform:write');

  const loadData = () => {
    setLoading(true);
    maintenanceApi.serviceCategories
      .list({ page_size: 100 })
      .then((res: any) => {
        const items = Array.isArray(res) ? res : (res?.results ?? []);
        setCategories(items as ServiceCategoryItem[]);
      })
      .catch((err: any) => {
        toast({ type: 'error', title: 'Failed to load service categories', description: err?.message });
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openNew = () => {
    setEditingCategory(null);
    setCode('');
    setName('');
    setIsActive(true);
    setInitialSnapshot(JSON.stringify({ code: '', name: '', is_active: true }));
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (cat: ServiceCategoryItem) => {
    setEditingCategory(cat);
    setCode(cat.code);
    setName(cat.name);
    setIsActive(cat.is_active ?? true);
    setInitialSnapshot(JSON.stringify({ code: cat.code, name: cat.name, is_active: cat.is_active ?? true }));
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return JSON.stringify({ code, name, is_active: isActive }) !== initialSnapshot;
  }, [code, name, isActive, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard unsaved changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrors({});
    setSubmitting(true);

    const payload: any = {
      code: code.trim().toUpperCase(),
      name: name.trim(),
      is_active: isActive,
    };

    try {
      if (editingCategory) {
        await maintenanceApi.serviceCategories.update(editingCategory.id, payload);
        toast({ type: 'success', title: 'Service category updated successfully' });
      } else {
        await maintenanceApi.serviceCategories.create(payload);
        toast({ type: 'success', title: 'Service category created successfully' });
      }
      setModalOpen(false);
      loadData();
    } catch (err: any) {
      const fieldErrs = extractFieldErrors(err);
      if (Object.keys(fieldErrs).length > 0) {
        setErrors(fieldErrs);
      } else {
        toast({ type: 'error', title: 'Save failed', description: err?.message || 'Error saving category' });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleActive = async (cat: ServiceCategoryItem) => {
    if (!canManage) return;
    const nextState = !(cat.is_active ?? true);
    try {
      await maintenanceApi.serviceCategories.update(cat.id, { is_active: nextState } as any);
      toast({
        type: 'success',
        title: nextState ? 'Category activated' : 'Category deactivated',
      });
      loadData();
    } catch (err: any) {
      toast({ type: 'error', title: 'Update failed', description: err?.message });
    }
  };

  const filteredCategories = useMemo(() => {
    return categories.filter((c) => {
      const q = search.toLowerCase();
      const matchesSearch =
        c.code.toLowerCase().includes(q) ||
        c.name.toLowerCase().includes(q);
      if (!matchesSearch) return false;

      const active = c.is_active ?? true;
      if (statusFilter === 'active' && !active) return false;
      if (statusFilter === 'inactive' && active) return false;

      return true;
    });
  }, [categories, search, statusFilter]);

  const columns: Column<ServiceCategoryItem>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (c) => <span className="font-mono text-xs font-semibold text-brand-950">{c.code}</span>,
    },
    {
      key: 'name',
      header: 'Category Name',
      render: (c) => <span className="text-sm font-medium text-slate-800">{c.name}</span>,
    },
    {
      key: 'is_active',
      header: 'Status',
      render: (c) => {
        const active = c.is_active ?? true;
        return (
          <Badge tone={active ? 'success' : 'neutral'} className="gap-1">
            {active ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
            {active ? 'ACTIVE' : 'INACTIVE'}
          </Badge>
        );
      },
    },
    {
      key: 'actions',
      header: '',
      render: (c) =>
        canManage ? (
          <div className="flex items-center justify-end gap-1">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => handleToggleActive(c)}
              title={c.is_active ?? true ? 'Deactivate' : 'Activate'}
              className="text-xs text-slate-500 hover:text-slate-800"
            >
              <Power size={13} className={(c.is_active ?? true) ? 'text-amber-600' : 'text-emerald-600'} />
              {(c.is_active ?? true) ? 'Deactivate' : 'Activate'}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => openEdit(c)}
              className="text-xs"
            >
              <Edit2 size={12} className="mr-1" />
              Edit
            </Button>
          </div>
        ) : null,
    },
  ];

  return (
    <div className="space-y-4">
      <Toolbar>
        <div className="flex flex-1 items-center gap-3">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Search by code or name..."
            className="sm:max-w-xs"
          />
          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            options={[
              { label: 'All Statuses', value: 'all' },
              { label: 'Active Only', value: 'active' },
              { label: 'Inactive Only', value: 'inactive' },
            ]}
            className="w-36"
          />
        </div>
        {canManage && (
          <Button variant="primary" size="sm" onClick={openNew} icon={Plus}>
            New Service Category
          </Button>
        )}
      </Toolbar>

      <DataTable<ServiceCategoryItem>
        data={filteredCategories}
        columns={columns}
        loading={loading}
        keyField={(c) => c.id}
        emptyTitle="No service categories found"
        emptyDescription="No workshop service categories have been defined yet."
      />

      {/* Add / Edit Modal */}
      <Modal
        open={modalOpen}
        onClose={handleCancel}
        title={editingCategory ? 'Edit Service Category' : 'New Service Category'}
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Category Code" required error={errors.code}>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. SC-OIL, SC-BRAKES"
              disabled={Boolean(editingCategory)}
            />
          </Field>

          <Field label="Category Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Oil Change, Brake Overhaul"
            />
          </Field>

          <Field label="Status">
            <Select
              value={isActive ? 'true' : 'false'}
              onChange={(e) => setIsActive(e.target.value === 'true')}
              options={[
                { label: 'Active', value: 'true' },
                { label: 'Inactive (Deactivated)', value: 'false' },
              ]}
            />
          </Field>

          <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCancel}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" loading={submitting}>
              {editingCategory ? 'Save Changes' : 'Create Category'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
