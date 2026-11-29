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
import { adminApi, extractResults, type CostCentre } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

export function CostCentresTab() {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const [costCentres, setCostCentres] = useState<CostCentre[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingCC, setEditingCC] = useState<CostCentre | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [oracleRef, setOracleRef] = useState('');
  const [status, setStatus] = useState('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const canWrite = can('platform:write');

  const loadData = () => {
    setLoading(true);
    adminApi.costCentres
      .list()
      .then((res) => setCostCentres(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingCC(null);
    setCode('');
    setName('');
    setOracleRef('');
    setStatus('active');
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (cc: CostCentre) => {
    setEditingCC(cc);
    setCode(cc.code);
    setName(cc.name);
    setOracleRef(cc.oracle_ref || '');
    setStatus(cc.status);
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
      oracle_ref: oracleRef.trim() || null,
      status,
      company: editingCC?.company || currentCompany?.id,
    };

    if (!payload.code || !payload.name) {
      setErrors({
        code: !payload.code ? 'Cost centre code is required' : '',
        name: !payload.name ? 'Cost centre name is required' : '',
      });
      setSubmitting(false);
      return;
    }

    try {
      if (editingCC) {
        await adminApi.costCentres.update(editingCC.id, payload);
        toast({ type: 'success', title: 'Cost centre updated', description: `${payload.name} has been updated.` });
      } else {
        await adminApi.costCentres.create(payload);
        toast({ type: 'success', title: 'Cost centre created', description: `${payload.name} has been created.` });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Could not save cost centre.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return costCentres;
    const q = search.toLowerCase();
    return costCentres.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.code.toLowerCase().includes(q) ||
        (c.oracle_ref && c.oracle_ref.toLowerCase().includes(q))
    );
  }, [costCentres, search]);

  const columns: Column<CostCentre>[] = [
    {
      key: 'code',
      header: 'Code',
      render: (c) => <span className="font-mono text-xs font-semibold text-brand-950">{c.code}</span>,
    },
    {
      key: 'name',
      header: 'Cost Centre Name',
      render: (c) => <span className="font-medium text-slate-900">{c.name}</span>,
    },
    {
      key: 'oracle_ref',
      header: 'ERP / Oracle Ref',
      render: (c) => <span className="font-mono text-xs text-slate-500">{c.oracle_ref || '—'}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (c) => <StatusBadge status={c.status} />,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (c) =>
        canWrite && (
          <Button variant="ghost" size="xs" icon={Edit2} onClick={() => openEdit(c)}>
            Edit
          </Button>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Cost Centres</h3>
          <p className="text-xs text-slate-500">GL cost allocation dimensions for expenses and maintenance jobs.</p>
        </div>
        {canWrite && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Cost Centre
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search code, name, ERP ref..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} cost centres</span>
      </Toolbar>

      <DataTable columns={columns} data={filtered} keyField={(c) => c.id} pageSize={10} loading={loading} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingCC ? 'Edit Cost Centre' : 'Add Cost Centre'}
        subtitle="Configure expense allocation cost centre"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Cost Centre Code" required error={errors.code}>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="e.g. CC-100"
              required
              disabled={!!editingCC}
            />
          </Field>

          <Field label="Cost Centre Name" required error={errors.name}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Faisalabad Fleet Operations"
              required
            />
          </Field>

          <Field label="ERP / Oracle Reference">
            <Input
              value={oracleRef}
              onChange={(e) => setOracleRef(e.target.value)}
              placeholder="e.g. 01.100.4120.00"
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
              {editingCC ? 'Save Changes' : 'Create Cost Centre'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
