import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { adminApi, extractResults, type NumberSequence } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

const DOC_TYPES = [
  { label: 'Rate Request (RRR)', value: 'rrr' },
  { label: 'Operational Job', value: 'job' },
  { label: 'Dispatch Trip', value: 'trip' },
  { label: 'Commercial Invoice', value: 'invoice' },
  { label: 'Credit Note', value: 'credit_note' },
  { label: 'Maintenance Job Card', value: 'maintenance_job' },
  { label: 'Driver Cash Advance', value: 'cash_advance' },
  { label: 'Expense Claim', value: 'expense_claim' },
];

const RESET_POLICIES = [
  { label: 'Never (Continuous)', value: 'never' },
  { label: 'Every Year (Yearly)', value: 'yearly' },
];

export function NumberSequencesTab() {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const [sequences, setSequences] = useState<NumberSequence[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingSeq, setEditingSeq] = useState<NumberSequence | null>(null);
  const [docType, setDocType] = useState('job');
  const [prefix, setPrefix] = useState('');
  const [nextNumber, setNextNumber] = useState(1);
  const [padding, setPadding] = useState(4);
  const [resetPolicy, setResetPolicy] = useState<'never' | 'yearly'>('yearly');
  const [submitting, setSubmitting] = useState(false);

  const canWrite = can('platform:write');

  const loadData = () => {
    setLoading(true);
    adminApi.numberSequences
      .list()
      .then((res) => setSequences(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingSeq(null);
    setDocType('job');
    setPrefix('JOB-2026-');
    setNextNumber(1001);
    setPadding(4);
    setResetPolicy('yearly');
    setModalOpen(true);
  };

  const openEdit = (seq: NumberSequence) => {
    setEditingSeq(seq);
    setDocType(seq.document_type);
    setPrefix(seq.prefix);
    setNextNumber(seq.next_number);
    setPadding(seq.padding);
    setResetPolicy(seq.reset_policy);
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);

    const payload = {
      company: editingSeq?.company || currentCompany?.id,
      document_type: docType,
      prefix: prefix.trim(),
      next_number: Number(nextNumber),
      padding: Number(padding),
      reset_policy: resetPolicy,
    };

    try {
      if (editingSeq) {
        await adminApi.numberSequences.update(editingSeq.id, payload);
        toast({ type: 'success', title: 'Sequence updated', description: `${prefix} has been updated.` });
      } else {
        await adminApi.numberSequences.create(payload);
        toast({ type: 'success', title: 'Sequence created', description: `${prefix} has been created.` });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Could not save number sequence.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return sequences;
    const q = search.toLowerCase();
    return sequences.filter(
      (s) => s.document_type.toLowerCase().includes(q) || s.prefix.toLowerCase().includes(q)
    );
  }, [sequences, search]);

  const columns: Column<NumberSequence>[] = [
    {
      key: 'document_type',
      header: 'Document Type',
      render: (s) => (
        <div>
          <span className="font-semibold text-brand-950">
            {DOC_TYPES.find((d) => d.value === s.document_type)?.label || s.document_type}
          </span>
          <p className="font-mono text-[11px] text-slate-400">code: {s.document_type}</p>
        </div>
      ),
    },
    {
      key: 'prefix',
      header: 'Prefix Format',
      render: (s) => (
        <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-800">
          {s.prefix}
        </span>
      ),
    },
    {
      key: 'next',
      header: 'Next Number',
      render: (s) => (
        <span className="font-mono text-xs font-semibold text-brand-700">
          {s.prefix}{String(s.next_number).padStart(s.padding, '0')}
        </span>
      ),
    },
    {
      key: 'policy',
      header: 'Reset Policy',
      render: (s) => (
        <Badge tone="neutral">
          {RESET_POLICIES.find((p) => p.value === s.reset_policy)?.label || s.reset_policy}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (s) =>
        canWrite && (
          <Button variant="ghost" size="xs" icon={Edit2} onClick={() => openEdit(s)}>
            Edit
          </Button>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Document Numbering Sequences</h3>
          <p className="text-xs text-slate-500">
            Automatic identifier prefixes and increment sequence format for operational and financial records.
          </p>
        </div>
        {canWrite && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Sequence
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search document type, prefix..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} sequences active</span>
      </Toolbar>

      <DataTable columns={columns} data={filtered} keyField={(s) => s.id} pageSize={10} loading={loading} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingSeq ? 'Edit Number Sequence' : 'Add Number Sequence'}
        subtitle="Configure auto-numbering rule"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Document Type" required>
            <Select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              options={DOC_TYPES}
              disabled={!!editingSeq}
            />
          </Field>

          <Field label="Prefix (with trailing delimiter)" required>
            <Input
              value={prefix}
              onChange={(e) => setPrefix(e.target.value)}
              placeholder="e.g. TRP-2026-"
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Next Sequence Number" required>
              <Input
                type="number"
                min={1}
                value={nextNumber}
                onChange={(e) => setNextNumber(Number(e.target.value))}
                required
              />
            </Field>

            <Field label="Zero Padding Digits" required>
              <Input
                type="number"
                min={1}
                max={10}
                value={padding}
                onChange={(e) => setPadding(Number(e.target.value))}
                required
              />
            </Field>
          </div>

          <Field label="Reset Policy" required>
            <Select
              value={resetPolicy}
              onChange={(e) => setResetPolicy(e.target.value as any)}
              options={RESET_POLICIES}
            />
          </Field>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" type="button" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" loading={submitting}>
              {editingSeq ? 'Save Changes' : 'Create Sequence'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
