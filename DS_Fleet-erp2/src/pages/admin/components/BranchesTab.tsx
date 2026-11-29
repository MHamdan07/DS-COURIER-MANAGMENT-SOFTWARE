import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { adminApi, extractResults, type Branch } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

const BRANCH_TYPES = [
  { label: 'Branch Office', value: 'branch' },
  { label: 'Regional Office', value: 'region' },
  { label: 'Head Office', value: 'head_office' },
];

const PROVINCES = [
  { label: 'Select province...', value: '' },
  { label: 'Punjab', value: 'punjab' },
  { label: 'Sindh', value: 'sindh' },
  { label: 'Khyber Pakhtunkhwa (KP)', value: 'kp' },
  { label: 'Balochistan', value: 'balochistan' },
  { label: 'Islamabad Capital Territory (ICT)', value: 'ict' },
  { label: 'Gilgit-Baltistan (GB)', value: 'gb' },
  { label: 'Azad Jammu & Kashmir (AJK)', value: 'ajk' },
];

export function BranchesTab() {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const [branches, setBranches] = useState<Branch[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingBranch, setEditingBranch] = useState<Branch | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [province, setProvince] = useState('');
  const [branchType, setBranchType] = useState('branch');
  const [status, setStatus] = useState('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const canWrite = can('platform:write');

  const loadData = () => {
    setLoading(true);
    adminApi.branches
      .list()
      .then((res) => setBranches(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingBranch(null);
    setCode('');
    setName('');
    setProvince('');
    setBranchType('branch');
    setStatus('active');
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (b: Branch) => {
    setEditingBranch(b);
    setCode(b.code);
    setName(b.name);
    setProvince(b.province || '');
    setBranchType(b.branch_type || 'branch');
    setStatus(b.status);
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
      province: province || null,
      branch_type: branchType,
      status,
      company: editingBranch?.company || currentCompany?.id,
    };

    if (!payload.code || !payload.name) {
      setErrors({
        code: !payload.code ? 'Branch code is required' : '',
        name: !payload.name ? 'Branch name is required' : '',
      });
      setSubmitting(false);
      return;
    }

    try {
      if (editingBranch) {
        await adminApi.branches.update(editingBranch.id, payload);
        toast({ type: 'success', title: 'Branch updated', description: `${payload.name} has been updated.` });
      } else {
        await adminApi.branches.create(payload);
        toast({ type: 'success', title: 'Branch created', description: `${payload.name} has been created.` });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Could not save branch.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return branches;
    const q = search.toLowerCase();
    return branches.filter(
      (b) => b.name.toLowerCase().includes(q) || b.code.toLowerCase().includes(q)
    );
  }, [branches, search]);

  const columns: Column<Branch>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (b) => <span className="font-mono text-xs font-semibold text-brand-950">{b.code}</span>,
    },
    {
      key: 'name',
      header: 'Branch Name',
      render: (b) => <span className="font-medium text-slate-900">{b.name}</span>,
    },
    {
      key: 'province',
      header: 'Province',
      render: (b) => {
        const found = PROVINCES.find((p) => p.value === b.province);
        return <span className="text-xs text-slate-700">{found ? found.label : (b.province || '—')}</span>;
      },
    },
    {
      key: 'type',
      header: 'Type',
      render: (b) => (
        <Badge tone="neutral">
          {BRANCH_TYPES.find((t) => t.value === b.branch_type)?.label || b.branch_type || 'General'}
        </Badge>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (b) => <StatusBadge status={b.status} />,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (b) =>
        canWrite && (
          <Button variant="ghost" size="xs" icon={Edit2} onClick={() => openEdit(b)}>
            Edit
          </Button>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Operating Branches</h3>
          <p className="text-xs text-slate-500">Configure logistics hubs, depots, and administrative offices.</p>
        </div>
        {canWrite && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Branch
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search branch code or name..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} branches registered</span>
      </Toolbar>

      <DataTable columns={columns} data={filtered} keyField={(b) => b.id} pageSize={10} loading={loading} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingBranch ? 'Edit Branch' : 'Add New Branch'}
        subtitle="Manage branch locations and operational scope"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Branch Code" required error={errors.code}>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="e.g. LHR-HUB"
              required
              disabled={!!editingBranch}
            />
          </Field>

          <Field label="Branch Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Lahore Multan Road Terminal"
              required
            />
          </Field>

          <Field label="Province">
            <Select
              value={province}
              onChange={(e) => setProvince(e.target.value)}
              options={PROVINCES}
            />
          </Field>

          <Field label="Branch Type" required>
            <Select
              value={branchType}
              onChange={(e) => setBranchType(e.target.value)}
              options={BRANCH_TYPES}
            />
          </Field>

          <Field label="Operating Status" required>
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
              {editingBranch ? 'Save Changes' : 'Create Branch'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
