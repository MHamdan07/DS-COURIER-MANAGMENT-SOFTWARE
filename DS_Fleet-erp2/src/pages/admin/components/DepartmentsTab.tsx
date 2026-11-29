import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { adminApi, extractResults, type Department } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

export function DepartmentsTab() {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingDept, setEditingDept] = useState<Department | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [status, setStatus] = useState('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const canWrite = can('platform:write');

  const loadData = () => {
    setLoading(true);
    adminApi.departments
      .list()
      .then((res) => setDepartments(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingDept(null);
    setCode('');
    setName('');
    setStatus('active');
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (d: Department) => {
    setEditingDept(d);
    setCode(d.code);
    setName(d.name);
    setStatus(d.status);
    setErrors({});
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setErrors({});

    const payload = {
      code: code.trim(),
      name: name.trim(),
      status,
      company: editingDept?.company || currentCompany?.id,
    };

    if (!payload.code || !payload.name) {
      setErrors({
        code: !payload.code ? 'Department code is required' : '',
        name: !payload.name ? 'Department name is required' : '',
      });
      setSubmitting(false);
      return;
    }

    try {
      if (editingDept) {
        await adminApi.departments.update(editingDept.id, payload);
        toast({ type: 'success', title: 'Department updated', description: `${payload.name} has been updated.` });
      } else {
        await adminApi.departments.create(payload);
        toast({ type: 'success', title: 'Department created', description: `${payload.name} has been created.` });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Could not save department.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return departments;
    const q = search.toLowerCase();
    return departments.filter(
      (d) => d.name.toLowerCase().includes(q) || d.code.toLowerCase().includes(q)
    );
  }, [departments, search]);

  const columns: Column<Department>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (d) => <span className="font-mono text-xs font-semibold text-brand-950">{d.code}</span>,
    },
    {
      key: 'name',
      header: 'Department Name',
      render: (d) => <span className="font-medium text-slate-900">{d.name}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (d) => <StatusBadge status={d.status} />,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (d) =>
        canWrite && (
          <Button variant="ghost" size="xs" icon={Edit2} onClick={() => openEdit(d)}>
            Edit
          </Button>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Organizational Departments</h3>
          <p className="text-xs text-slate-500">Functional business units and operational divisions.</p>
        </div>
        {canWrite && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Department
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search department..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} departments</span>
      </Toolbar>

      <DataTable columns={columns} data={filtered} keyField={(d) => d.id} pageSize={10} loading={loading} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingDept ? 'Edit Department' : 'Add New Department'}
        subtitle="Manage organizational departments"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Department Code" required error={errors.code}>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="e.g. OPS"
              required
              disabled={!!editingDept}
            />
          </Field>

          <Field label="Department Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Fleet Operations"
              required
            />
          </Field>

          <Field label="Status" required>
            <Select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              options={[
                { label: 'Active', value: 'active' },
                { label: 'Inactive', value: 'inactive' },
              ]}
            />
          </Field>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" type="button" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" loading={submitting}>
              {editingDept ? 'Save Changes' : 'Create Department'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
