import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, Truck } from 'lucide-react';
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
  type VehicleType,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

const CATEGORY_CHOICES = [
  { label: 'Prime Mover', value: 'prime_mover' },
  { label: 'Truck (Rigid)', value: 'truck_rigid' },
  { label: 'Trailer', value: 'trailer' },
  { label: 'Container', value: 'container' },
  { label: 'Other', value: 'other' },
];

export function VehicleTypesTab() {
  const { can } = useAuth();
  const toast = useToast();
  const [types, setTypes] = useState<VehicleType[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingType, setEditingType] = useState<VehicleType | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [category, setCategory] = useState('prime_mover');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canEdit = can('fleet:write');

  const loadData = () => {
    setLoading(true);
    masterdataApi.vehicleTypes
      .list()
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
    setCategory('prime_mover');
    setInitialSnapshot(JSON.stringify({ code: '', name: '', category: 'prime_mover' }));
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (vt: VehicleType) => {
    setEditingType(vt);
    setCode(vt.code);
    setName(vt.name);
    const cat = vt.category || 'prime_mover';
    setCategory(cat);
    setInitialSnapshot(JSON.stringify({ code: vt.code, name: vt.name, category: cat }));
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return JSON.stringify({ code, name, category }) !== initialSnapshot;
  }, [code, name, category, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!code.trim()) newErrors.code = 'Code is required';
    if (!name.trim()) newErrors.name = 'Name is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      code: code.trim(),
      name: name.trim(),
      category: category as any,
    };

    try {
      if (editingType) {
        await masterdataApi.vehicleTypes.update(editingType.id, payload);
        toast({ type: 'success', title: 'Vehicle type updated' });
      } else {
        await masterdataApi.vehicleTypes.create(payload);
        toast({ type: 'success', title: 'Vehicle type created' });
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
          title: 'Could not save vehicle type',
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
      t.category.toLowerCase().includes(search.toLowerCase()),
  );

  const columns: Column<VehicleType>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (t) => <span className="font-mono text-xs font-semibold text-brand-900">{t.code}</span>,
    },
    {
      key: 'name',
      header: 'Name',
      render: (t) => (
        <div className="flex items-center gap-2">
          <Truck size={14} className="text-slate-400" />
          <span className="font-medium text-slate-800">{t.name}</span>
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      render: (t) => {
        const tone = t.category === 'prime_mover' ? 'info' : t.category === 'trailer' ? 'success' : 'neutral';
        return <Badge tone={tone}>{t.category.replace('_', ' ').toUpperCase()}</Badge>;
      },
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
          <h2 className="text-base font-semibold text-brand-950">Vehicle Types</h2>
          <p className="text-xs text-slate-500">
            Define truck, trailer, and prime-mover fleet categories.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Vehicle Type
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search by code, name, category..."
          className="sm:max-w-xs"
        />
      </Toolbar>

      <DataTable<VehicleType>
        columns={columns}
        data={filtered}
        keyField={(t) => t.id}
        loading={loading}
        emptyTitle="No vehicle types found"
        emptyDescription="No fleet vehicle types have been defined yet."
      />

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        dirty={isDirty}
        title={editingType ? 'Edit Vehicle Type' : 'Add Vehicle Type'}
        subtitle="Manage fleet classifications for scheduling and load constraints."
        size="sm"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Type Code" required error={errors.code}>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. TRUCK_HEAVY_30T"
              disabled={!!editingType}
              error={!!errors.code}
            />
          </Field>

          <Field label="Display Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. 30-Ton Heavy Prime Mover"
              error={!!errors.name}
            />
          </Field>

          <Field label="Category" required error={errors.category}>
            <Select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              options={CATEGORY_CHOICES}
            />
          </Field>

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
