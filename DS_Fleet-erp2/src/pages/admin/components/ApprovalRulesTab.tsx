import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, Trash2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import {
  adminApi,
  extractResults,
  type ApprovalRule,
  type PlatformRole,
  type Department,
  type PlatformUser,
} from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

const APPROVAL_DOC_TYPES = [
  { label: 'Requisition (RRR)', value: 'rrr' },
  { label: 'Operational Job', value: 'job' },
  { label: 'Dispatch Trip', value: 'dispatch' },
  { label: 'Expense Claim', value: 'expense' },
  { label: 'Maintenance Work Order', value: 'maintenance' },
  { label: 'Requisition', value: 'requisition' },
  { label: 'Purchase Request', value: 'purchase' },
  { label: 'Customer Invoice', value: 'invoice' },
  { label: 'Stock Adjustment', value: 'adjustment' },
  { label: 'Fuel Issue', value: 'fuel' },
  { label: 'Incentive Claim', value: 'incentive' },
];

const DOC_APPROVE_PERMISSIONS: Record<string, string[]> = {
  rrr: ['rrr:write', 'approvals:write', 'rrr:approve'],
  job: ['jobs:approve', 'jobs:write'],
  dispatch: ['trips:approve', 'dispatch:approve', 'dispatch:write'],
  expense: ['expenses:approve'],
  maintenance: ['maintenance:approve', 'maintenance:write'],
  requisition: ['requisitions:approve', 'inventory:approve'],
  purchase: ['purchase:approve', 'finance:approve'],
  invoice: ['invoices:approve', 'invoices:post'],
  adjustment: ['stock:approve', 'inventory:approve'],
  fuel: ['fuel:approve', 'fuel:write'],
  incentive: ['incentives:approve'],
};

export function ApprovalRulesTab() {
  const { currentCompany, can } = useAuth();
  const toast = useToast();
  const { currencyCode } = getAppSettings();
  const [rules, setRules] = useState<ApprovalRule[]>([]);
  const [roles, setRoles] = useState<PlatformRole[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<PlatformUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<ApprovalRule | null>(null);
  const [docType, setDocType] = useState('expense');
  const [minAmount, setMinAmount] = useState('0.00');
  const [maxAmount, setMaxAmount] = useState('');
  const [level, setLevel] = useState(1);
  const [approverType, setApproverType] = useState<'role' | 'department' | 'user'>('role');
  const [approverRole, setApproverRole] = useState('');
  const [approverDepartment, setApproverDepartment] = useState('');
  const [approverUser, setApproverUser] = useState('');
  const [approverScope, setApproverScope] = useState<'company' | 'same_branch'>('company');
  const [status, setStatus] = useState('active');
  const [submitting, setSubmitting] = useState(false);

  const canWrite = can('approvals:write');

  const loadData = () => {
    setLoading(true);
    Promise.all([
      adminApi.approvalRules.list().then(extractResults),
      adminApi.roles.list().then(extractResults),
      adminApi.departments.list().then(extractResults).catch(() => []),
      adminApi.users.list({ page_size: 100 }).then(extractResults).catch(() => []),
    ])
      .then(([r, rolesList, deptsList, usersList]) => {
        setRules(r);
        setRoles(rolesList);
        setDepartments(deptsList);
        setUsers(usersList);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  // Filter roles: strictly exclude Auditor, Management, Store Keeper, Dispatcher (#16)
  const eligibleRoles = useMemo(() => {
    return roles.filter((role) => {
      const code = (role.code || '').toLowerCase();
      if (['auditor', 'management', 'store_keeper', 'dispatcher'].includes(code)) {
        return false;
      }
      if (code === 'super_admin') return true;
      const requiredPerms = DOC_APPROVE_PERMISSIONS[docType] || [`${docType}:approve`];
      if (role.permissions && role.permissions.length > 0) {
        return role.permissions.some(
          (p) => requiredPerms.includes(p) || p.endsWith(':approve') || p === 'all'
        );
      }
      return true;
    });
  }, [roles, docType]);

  // Filter departments: exclude inactive departments and Audit (AUD) (#50)
  const eligibleDepartments = useMemo(() => {
    return departments.filter((d) => {
      if (d.status && d.status !== 'active') return false;
      const code = (d.code || '').toUpperCase();
      const name = (d.name || '').toLowerCase();
      if (code === 'AUD' || name.includes('audit')) return false;
      return true;
    });
  }, [departments]);

  const openAdd = () => {
    setEditingRule(null);
    setDocType('expense');
    setMinAmount('0.00');
    setMaxAmount('');
    setLevel(1);
    setApproverType('role');
    if (eligibleRoles.length > 0) {
      setApproverRole(eligibleRoles[0].id);
    } else if (roles.length > 0) {
      setApproverRole(roles[0].id);
    } else {
      setApproverRole('');
    }
    setApproverDepartment(eligibleDepartments.length > 0 ? eligibleDepartments[0].id : '');
    setApproverUser(users.length > 0 ? users[0].id : '');
    setApproverScope('company');
    setStatus('active');
    setModalOpen(true);
  };

  const openEdit = (r: ApprovalRule) => {
    setEditingRule(r);
    setDocType(r.document_type);
    setMinAmount(String(r.min_amount));
    setMaxAmount(r.max_amount !== null && r.max_amount !== undefined ? String(r.max_amount) : '');
    setLevel(r.level);
    setApproverType((r.approver_type as any) || 'role');
    setApproverRole(r.approver_role || '');
    setApproverDepartment(r.approver_department || '');
    setApproverUser(r.approver_user || '');
    setApproverScope(r.approver_scope);
    setStatus(r.status);
    setModalOpen(true);
  };

  const handleDelete = async (id: string) => {
    try {
      await adminApi.approvalRules.delete(id);
      toast({ type: 'success', title: 'Rule deleted', description: 'Approval rule removed.' });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Delete failed',
        description: err instanceof ApiError ? err.message : 'Could not delete rule.',
      });
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);

    const payload = {
      company: editingRule?.company || currentCompany?.id,
      document_type: docType,
      min_amount: minAmount,
      max_amount: maxAmount ? maxAmount : null,
      level: Number(level),
      approver_type: approverType,
      approver_role: approverType === 'role' ? approverRole || null : null,
      approver_department: approverType === 'department' ? approverDepartment || null : null,
      approver_user: approverType === 'user' ? approverUser || null : null,
      approver_scope: approverScope,
      status,
    };

    try {
      if (editingRule) {
        await adminApi.approvalRules.update(editingRule.id, payload);
        toast({ type: 'success', title: 'Rule updated', description: 'Approval rule updated.' });
      } else {
        await adminApi.approvalRules.create(payload);
        toast({ type: 'success', title: 'Rule created', description: 'Approval rule created.' });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Could not save approval rule.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = useMemo(() => {
    if (!search) return rules;
    const q = search.toLowerCase();
    return rules.filter(
      (r) =>
        r.document_type.toLowerCase().includes(q) ||
        (r.approver_role_code && r.approver_role_code.toLowerCase().includes(q)) ||
        (r.approver_role_name && r.approver_role_name.toLowerCase().includes(q)) ||
        (r.approver_department_name && r.approver_department_name.toLowerCase().includes(q)) ||
        (r.approver_user_name && r.approver_user_name.toLowerCase().includes(q))
    );
  }, [rules, search]);

  const columns: Column<ApprovalRule>[] = [
    {
      key: 'document_type',
      header: 'Document Type',
      render: (r) => (
        <div>
          <span className="font-semibold text-brand-950">
            {APPROVAL_DOC_TYPES.find((d) => d.value === r.document_type)?.label || r.document_type}
          </span>
          <p className="font-mono text-[11px] text-slate-400">Level {r.level} Approval</p>
        </div>
      ),
    },
    {
      key: 'threshold',
      header: 'Amount Threshold',
      render: (r) => (
        <span className="font-medium text-slate-800">
          {formatCurrency(Number(r.min_amount))}
          {r.max_amount !== null && r.max_amount !== undefined
            ? ` — ${formatCurrency(Number(r.max_amount))}`
            : ' and above'}
        </span>
      ),
    },
    {
      key: 'approver',
      header: 'Approver',
      render: (r) => {
        const type = r.approver_type || 'role';
        if (type === 'user') {
          return (
            <div className="flex flex-col gap-0.5">
              <Badge tone="info">User</Badge>
              <span className="text-xs font-medium text-slate-800">
                {r.approver_user_name || users.find((u) => u.id === r.approver_user)?.full_name || 'Specific User'}
              </span>
            </div>
          );
        }
        if (type === 'department') {
          return (
            <div className="flex flex-col gap-0.5">
              <Badge tone="neutral">Department</Badge>
              <span className="text-xs font-medium text-slate-800">
                {r.approver_department_name || departments.find((d) => d.id === r.approver_department)?.name || 'Department'}
              </span>
            </div>
          );
        }
        const foundRole = roles.find((role) => role.id === r.approver_role);
        return (
          <div className="flex flex-col gap-0.5">
            <Badge tone="neutral">Role</Badge>
            <span className="text-xs font-medium text-slate-800">
              {r.approver_role_name || foundRole?.name || r.approver_role_code || 'Role'}
            </span>
          </div>
        );
      },
    },
    {
      key: 'scope',
      header: 'Scope',
      render: (r) => (
        <span className="text-xs text-slate-600">
          {r.approver_scope === 'same_branch' ? 'Same Branch Only' : 'Company Wide'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (r) =>
        canWrite && (
          <div className="flex items-center justify-end gap-1">
            <Button variant="ghost" size="xs" icon={Edit2} onClick={() => openEdit(r)}>
              Edit
            </Button>
            <Button
              variant="ghost"
              size="xs"
              className="text-rose-600 hover:bg-rose-50"
              icon={Trash2}
              onClick={() => handleDelete(r.id)}
            >
              Delete
            </Button>
          </div>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-brand-950">Multi-tier Approval Rules</h3>
          <p className="text-xs text-slate-500">
            Define approval thresholds, signatory roles, departments, or designated users for operational and financial documents.
          </p>
        </div>
        {canWrite && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Add Approval Rule
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput value={search} onChange={setSearch} placeholder="Search document type, approver..." className="sm:max-w-xs" />
        <span className="text-xs text-slate-400 sm:ml-auto">{filtered.length} approval rules defined</span>
      </Toolbar>

      <DataTable columns={columns} data={filtered} keyField={(r) => r.id} pageSize={10} loading={loading} />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingRule ? 'Edit Approval Rule' : 'Add Approval Rule'}
        subtitle="Configure workflow signoff rule"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Document Type" required>
            <Select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              options={APPROVAL_DOC_TYPES}
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label={`Minimum Amount (${currencyCode})`} required>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={minAmount}
                onChange={(e) => setMinAmount(e.target.value)}
                required
              />
            </Field>

            <Field label={`Maximum Amount (${currencyCode}, leave empty for no limit)`}>
              <Input
                type="number"
                step="0.01"
                min="0"
                value={maxAmount}
                onChange={(e) => setMaxAmount(e.target.value)}
                placeholder="No limit"
              />
            </Field>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Approval Level" required hint="Tier order (1 = first approval)">
              <Input
                type="number"
                min={1}
                max={5}
                value={level}
                onChange={(e) => setLevel(Number(e.target.value))}
                required
              />
            </Field>

            <Field label="Approver Type" required hint="Select who signs off (#15)">
              <Select
                value={approverType}
                onChange={(e) => setApproverType(e.target.value as any)}
                options={[
                  { label: 'Role', value: 'role' },
                  { label: 'Department', value: 'department' },
                  { label: 'Specific User', value: 'user' },
                ]}
              />
            </Field>
          </div>

          {approverType === 'role' && (
            <Field label="Signatory Role" required hint="Auditor and non-approvers excluded (#16)">
              <Select
                value={approverRole}
                onChange={(e) => setApproverRole(e.target.value)}
                options={eligibleRoles.map((ro) => ({
                  label: `${ro.name} (${ro.code})`,
                  value: ro.id,
                }))}
              />
            </Field>
          )}

          {approverType === 'department' && (
            <Field label="Approver Department" required hint="Approvers belonging to this department">
              <Select
                value={approverDepartment}
                onChange={(e) => setApproverDepartment(e.target.value)}
                options={eligibleDepartments.map((d) => ({
                  label: `${d.name} (${d.code})`,
                  value: d.id,
                }))}
              />
            </Field>
          )}

          {approverType === 'user' && (
            <Field label="Specific User" required hint="Only this user can approve">
              <Select
                value={approverUser}
                onChange={(e) => setApproverUser(e.target.value)}
                options={users.map((u) => ({
                  label: `${u.full_name} (${u.email})`,
                  value: u.id,
                }))}
              />
            </Field>
          )}

          <Field label="Approver Scope" required>
            <Select
              value={approverScope}
              onChange={(e) => setApproverScope(e.target.value as any)}
              options={[
                { label: 'Company Wide (Any branch approver)', value: 'company' },
                { label: 'Same Branch Only (Must match request branch)', value: 'same_branch' },
              ]}
            />
          </Field>

          <Field label="Rule Status" required>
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
              {editingRule ? 'Save Changes' : 'Create Rule'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
