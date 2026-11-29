import { useCallback, useEffect, useMemo, useState } from 'react';
import { Plus, Shield, UserX, UserCheck, ShieldAlert, Trash2, Mail, Key } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Tabs } from '@/components/ui/Tabs';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { Avatar } from '@/components/ui/Avatar';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { Modal } from '@/components/ui/Modal';
import { Field, Select, Input } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatDateTime, formatDate, cn } from '@/lib/utils';
import { ApiError } from '@/lib/apiClient';
import { getErrorMessage } from '@/lib/errorUtils';

import {
  adminApi,
  extractResults,
  type PlatformUser,
  type PlatformRole,
  type PlatformPermission,
  type UserRoleAssignment,
  type Branch,
} from '@/lib/adminApi';
import { NewUserModal } from './NewUserModal';

export function UsersPage() {
  const toast = useToast();
  const { user: currentUser, roles: userRoles, currentCompany, can } = useAuth();
  const isSuperAdmin = userRoles?.includes('super_admin') || currentUser?.role === 'super_admin' || currentUser?.roles?.includes('super_admin');
  const [tab, setTab] = useState<'users' | 'roles' | 'permissions'>('users');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'suspended'>('all');

  const [users, setUsers] = useState<PlatformUser[]>([]);
  const [roles, setRoles] = useState<PlatformRole[]>([]);
  const [permissions, setPermissions] = useState<PlatformPermission[]>([]);
  const [assignments, setAssignments] = useState<UserRoleAssignment[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(false);

  // Suspend / Reactivate action state
  const [targetUser, setTargetUser] = useState<PlatformUser | null>(null);
  const [actionType, setActionType] = useState<'suspend' | 'reactivate' | null>(null);
  const [actionSubmitting, setActionSubmitting] = useState(false);

  // Manage Roles Modal state
  const [roleUser, setRoleUser] = useState<PlatformUser | null>(null);
  const [selectedRoleId, setSelectedRoleId] = useState('');
  const [selectedBranchId, setSelectedBranchId] = useState('');
  const [validFrom, setValidFrom] = useState('');
  const [validTo, setValidTo] = useState('');
  const [assigningRole, setAssigningRole] = useState(false);
  const [viewingRole, setViewingRole] = useState<PlatformRole | null>(null);
  const [togglingCode, setTogglingCode] = useState<string | null>(null);
  const [permSearch, setPermSearch] = useState('');
  const [resetResult, setResetResult] = useState<{ email: string; tempPassword: string } | null>(null);

  const canWriteUsers = can('users:write');

  const handleTogglePermission = async (permCode: string, currentlyAssigned: boolean) => {
    if (!viewingRole) return;
    setTogglingCode(permCode);
    try {
      const res = await adminApi.roles.togglePermission(viewingRole.id, {
        permission_code: permCode,
        granted: !currentlyAssigned,
      });
      const updatedPermissions = !currentlyAssigned
        ? [...(viewingRole.permissions || []), permCode]
        : (viewingRole.permissions || []).filter((c) => c !== permCode);
      const updatedRole = { ...viewingRole, permissions: updatedPermissions };
      setViewingRole(updatedRole);
      setRoles((prev) => prev.map((r) => (r.id === viewingRole.id ? updatedRole : r)));

      if (res.warnings && res.warnings.length > 0) {
        toast({
          type: 'warning',
          title: 'Maker-Checker Warning',
          description: res.warnings.join('; '),
        });
      } else {
        toast({
          type: 'success',
          title: 'Permission Updated',
          description: res.detail,
        });
      }
    } catch (err) {
      toast({
        type: 'error',
        title: 'Update Failed',
        description: err instanceof ApiError ? err.message : 'Failed to update permission',
      });
    } finally {
      setTogglingCode(null);
    }
  };

  const loadData = useCallback(() => {
    setLoading(true);
    Promise.all([
      adminApi.users.list().then(extractResults),
      adminApi.roles.list().then(extractResults),
      adminApi.permissions.list({ page_size: 200 }).then(extractResults),
      adminApi.userRoleAssignments.list().then(extractResults),
      adminApi.branches.list().then(extractResults),
    ])
      .then(([u, r, p, a, b]) => {
        setUsers(u);
        setRoles(r);
        setPermissions(p);
        setAssignments(a);
        setBranches(b);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : 'Failed to load administration data');
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Map user ID to role assignments
  const userAssignmentsMap = useMemo(() => {
    const map = new Map<string, UserRoleAssignment[]>();
    for (const a of assignments) {
      const list = map.get(a.user) || [];
      list.push(a);
      map.set(a.user, list);
    }
    return map;
  }, [assignments]);

  // Compute active user count per role
  const roleUserCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const a of assignments) {
      counts[a.role] = (counts[a.role] ?? 0) + 1;
    }
    return counts;
  }, [assignments]);

  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      if (statusFilter !== 'all' && u.status !== statusFilter) return false;
      if (!search) return true;
      const q = search.toLowerCase();
      const userRoles = (userAssignmentsMap.get(u.id) || [])
        .map((a) => a.role_name || a.role)
        .join(' ')
        .toLowerCase();
      return (
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        (u.department_name && u.department_name.toLowerCase().includes(q)) ||
        userRoles.includes(q)
      );
    });
  }, [users, search, statusFilter, userAssignmentsMap]);

  const groupedPermissions = useMemo(() => {
    if (!viewingRole) return [];
    const allPerms =
      permissions.length > 0
        ? permissions
        : (viewingRole.permissions || []).map((code) => ({
            id: code,
            code,
            module: code.split(':')[0] || 'general',
            action: code.split(':')[1] || '',
          }));

    const filtered = allPerms.filter((p) => {
      if (!permSearch) return true;
      const q = permSearch.toLowerCase();
      return p.code.toLowerCase().includes(q) || (p.module && p.module.toLowerCase().includes(q));
    });

    const groups = new Map<string, typeof filtered>();
    for (const p of filtered) {
      const mod = p.module || p.code.split(':')[0] || 'general';
      const list = groups.get(mod) || [];
      list.push(p);
      groups.set(mod, list);
    }
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [permissions, viewingRole, permSearch]);

  // Handlers for Suspend / Reactivate
  async function handleConfirmStatusAction() {
    if (!targetUser || !actionType) return;
    setActionSubmitting(true);
    try {
      if (actionType === 'suspend') {
        await adminApi.users.suspend(targetUser.id);
        toast({
          type: 'success',
          title: 'User Suspended',
          description: `${targetUser.full_name} has been suspended and their sessions terminated.`,
        });
      } else {
        await adminApi.users.reactivate(targetUser.id);
        toast({
          type: 'success',
          title: 'User Reactivated',
          description: `${targetUser.full_name} is now active.`,
        });
      }
      setTargetUser(null);
      setActionType(null);
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: `Could not ${actionType} user`,
        description: getErrorMessage(err, 'Failed to update user status'),
      });
    } finally {
      setActionSubmitting(false);
    }
  }

  // Handlers for User Roles
  async function handleAssignRole() {
    if (!roleUser || !selectedRoleId) return;
    setAssigningRole(true);
    try {
      const companyId = currentCompany?.id || branches[0]?.company;
      await adminApi.userRoleAssignments.create({
        user: roleUser.id,
        role: selectedRoleId,
        company: companyId,
        branch: selectedBranchId || null,
        valid_from: validFrom || undefined,
        valid_to: validTo || null,
      });
      toast({
        type: 'success',
        title: 'Role Assigned',
        description: `Role added for ${roleUser.full_name}.`,
      });
      setSelectedRoleId('');
      setSelectedBranchId('');
      setValidFrom('');
      setValidTo('');
      // Reload assignments
      const updatedAssignments = await adminApi.userRoleAssignments.list().then(extractResults);
      setAssignments(updatedAssignments);
    } catch (err) {
      const errorMsg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
          ? err.message
          : 'Role assignment failed';
      toast({
        type: 'error',
        title: 'Could not assign role',
        description: errorMsg,
      });
    } finally {
      setAssigningRole(false);
    }
  }

  async function handleRemoveRole(assignmentId: string) {
    try {
      await adminApi.userRoleAssignments.delete(assignmentId);
      toast({
        type: 'success',
        title: 'Role Removed',
        description: 'The role assignment has been removed.',
      });
      const updatedAssignments = await adminApi.userRoleAssignments.list().then(extractResults);
      setAssignments(updatedAssignments);
    } catch (err) {
      const errorMsg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
          ? err.message
          : 'Role removal failed';
      toast({
        type: 'error',
        title: 'Could not remove role',
        description: errorMsg,
      });
    }
  }

  const columns: Column<PlatformUser>[] = [
    {
      key: 'name',
      header: 'User',
      render: (u) => (
        <div className="flex items-center gap-3">
          <Avatar name={u.full_name} size="sm" />
          <div>
            <p className="font-semibold text-brand-950">{u.full_name}</p>
            <p className="text-xs text-slate-500">{u.email}</p>
            {u.phone && <p className="text-[11px] text-slate-400">{u.phone}</p>}
          </div>
        </div>
      ),
    },
    {
      key: 'department',
      header: 'Department',
      render: (u) => (
        <span className="text-xs font-medium text-slate-700">
          {u.department_name ?? '—'}
        </span>
      ),
    },
    {
      key: 'roles',
      header: 'Assigned Roles',
      render: (u) => {
        const userRoles = userAssignmentsMap.get(u.id) || [];
        if (!userRoles.length) {
          return <span className="text-xs text-slate-400 italic">No roles assigned</span>;
        }
        // Deduplicate assignments by role and branch scope for clean display
        const seen = new Set<string>();
        const uniqueRoles = userRoles.filter((a) => {
          const key = `${a.role_name || a.role}:${a.branch_name || 'all'}`;
          if (seen.has(key)) return false;
          seen.add(key);
          return true;
        });

        return (
          <div className="flex flex-wrap gap-1">
            {uniqueRoles.map((a) => (
              <Badge key={a.id} tone="neutral">
                {a.role_name || a.role}
                {a.branch_name ? ` (${a.branch_name})` : ''}
              </Badge>
            ))}
          </div>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      render: (u) => <StatusBadge status={u.status} />,
    },
    {
      key: 'created_at',
      header: 'Created',
      render: (u) => (
        <span className="text-xs text-slate-500">{formatDateTime(u.created_at)}</span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (u) => {
        const isSelf = currentUser?.id === u.id;
        return (
          <div className="flex items-center justify-end gap-1.5">
            <Button
              variant="secondary"
              size="xs"
              icon={Shield}
              onClick={() => setRoleUser(u)}
            >
              Roles
            </Button>

            {canWriteUsers && !isSelf && (
              <>
                {/* Reset Password: available for every user who is not suspended or revoked (active or invited), regardless of creation method */}
                {u.status !== 'suspended' && u.status !== 'revoked' && (
                  <Button
                    variant="ghost"
                    size="xs"
                    className="text-brand-600 hover:bg-brand-50 hover:text-brand-700"
                    icon={Key}
                    onClick={async () => {
                      try {
                        const res = await adminApi.users.resetPassword(u.id);
                        if (res.temporary_password) {
                          setResetResult({ email: u.email, tempPassword: res.temporary_password });
                        }
                        toast({
                          type: 'success',
                          title: 'Password reset',
                          description: `New temporary password generated for ${u.email}`,
                        });
                        loadData();
                      } catch (err) {
                        toast({ type: 'error', title: 'Reset failed', description: getErrorMessage(err) });
                      }
                    }}
                  >
                    Reset Password
                  </Button>
                )}

                {/* For users still in "invited" status, keep "Resend Invite" and "Revoke Invite" */}
                {u.status === 'invited' && (
                  <>
                    <Button
                      variant="ghost"
                      size="xs"
                      className="text-brand-600 hover:bg-brand-50 hover:text-brand-700"
                      icon={Mail}
                      onClick={async () => {
                        try {
                          await adminApi.users.resendInvite(u.id);
                          toast({ type: 'success', title: 'Invite resent', description: `Invite email resent to ${u.email}` });
                        } catch (err) {
                          toast({ type: 'error', title: 'Resend failed', description: getErrorMessage(err) });
                        }
                      }}
                    >
                      Resend Invite
                    </Button>
                    <Button
                      variant="ghost"
                      size="xs"
                      className="text-amber-600 hover:bg-amber-50 hover:text-amber-700"
                      icon={Trash2}
                      onClick={async () => {
                        if (!window.confirm(`Revoke invitation for ${u.email}?`)) return;
                        try {
                          await adminApi.users.revokeInvite(u.id);
                          toast({ type: 'success', title: 'Invite revoked', description: `Invitation for ${u.email} has been revoked.` });
                          loadData();
                        } catch (err) {
                          toast({ type: 'error', title: 'Revocation failed', description: getErrorMessage(err) });
                        }
                      }}
                    >
                      Revoke Invite
                    </Button>
                    <Button
                      variant="ghost"
                      size="xs"
                      className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                      icon={UserX}
                      onClick={() => {
                        setTargetUser(u);
                        setActionType('suspend');
                      }}
                    >
                      Suspend
                    </Button>
                  </>
                )}

                {u.status === 'active' && (
                  <Button
                    variant="ghost"
                    size="xs"
                    className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                    icon={UserX}
                    onClick={() => {
                      setTargetUser(u);
                      setActionType('suspend');
                    }}
                  >
                    Suspend
                  </Button>
                )}

                {u.status === 'suspended' && (
                  <Button
                    variant="ghost"
                    size="xs"
                    className="text-emerald-600 hover:bg-emerald-50 hover:text-emerald-700"
                    icon={UserCheck}
                    onClick={() => {
                      setTargetUser(u);
                      setActionType('reactivate');
                    }}
                  >
                    Reactivate
                  </Button>
                )}
              </>
            )}

          </div>
        );
      },
    },
  ];

  // Group permissions by module
  const permissionsByModule = useMemo(() => {
    const map = new Map<string, PlatformPermission[]>();
    for (const p of permissions) {
      const list = map.get(p.module) || [];
      list.push(p);
      map.set(p.module, list);
    }
    return map;
  }, [permissions]);

  return (
    <div>
      <PageHeader
        title="Users & Access Control"
        description="Manage platform users, role assignments, security status, and system permissions."
        breadcrumbs={[{ label: 'Administration' }, { label: 'Users & Roles' }]}
        actions={
          canWriteUsers && (
            <Button
              variant="primary"
              size="sm"
              icon={Plus}
              onClick={() => setShowNew(true)}
            >
              Invite User
            </Button>
          )
        }
      />

      {error && <Card className="mb-4 p-4 text-sm text-rose-700">{error}</Card>}

      <Tabs
        className="mb-5"
        value={tab}
        onChange={(v) => setTab(v as 'users' | 'roles' | 'permissions')}
        tabs={[
          { id: 'users', label: 'Users', count: users.length },
          { id: 'roles', label: 'Roles', count: roles.length },
          { id: 'permissions', label: 'Permissions Registry', count: permissions.length },
        ]}
      />

      {tab === 'users' && (
        <>
          <Toolbar>
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search name, email, role, department..."
              className="sm:max-w-xs"
            />
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-slate-500">Status:</span>
              <div className="flex rounded-md bg-slate-100 p-0.5 text-xs font-medium">
                {(['all', 'active', 'suspended'] as const).map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => setStatusFilter(s)}
                    className={`rounded px-2.5 py-1 capitalize transition-colors ${
                      statusFilter === s ? 'bg-white font-semibold text-brand-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          </Toolbar>
          <Card>
            {loading ? (
              <div className="p-5">
                <TableSkeleton columns={6} />
              </div>
            ) : (
              <DataTable
                columns={columns}
                data={filteredUsers}
                keyField={(u) => u.id}
                pageSize={10}
              />
            )}
          </Card>
        </>
      )}

      {tab === 'roles' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {roles.map((r) => {
              const activeCount = roleUserCounts[r.id] ?? roleUserCounts[r.code] ?? 0;
              return (
                <Card
                  key={r.id}
                  onClick={() => setViewingRole(r)}
                  className="p-4 transition-all hover:shadow-md hover:border-brand-300 cursor-pointer"
                >
                  <div className="flex items-center justify-between">
                    <p className="text-[14px] font-semibold text-brand-950">{r.name}</p>
                    {r.is_system && (
                      <Badge tone="neutral">
                        System
                      </Badge>
                    )}
                  </div>
                  <p className="mt-1 font-mono text-xs text-slate-400">code: {r.code}</p>
                  <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                    <span className="text-xs text-slate-500">Active Assignments</span>
                    <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-700">
                      {activeCount} {activeCount === 1 ? 'user' : 'users'}
                    </span>
                  </div>
                </Card>
              );
            })}
          </div>
        </div>
      )}

      {tab === 'permissions' && (
        <div className="space-y-6">
          <Card className="p-4">
            <h3 className="font-semibold text-brand-950">System Permissions Registry</h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Complete catalog of granular permissions recognized by the backend policy engine.
            </p>
          </Card>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {Array.from(permissionsByModule.entries()).map(([moduleName, modulePerms]) => (
              <Card key={moduleName} className="overflow-hidden">
                <div className="border-b border-slate-100 bg-slate-50/70 px-4 py-3">
                  <h4 className="text-sm font-semibold capitalize text-brand-950">
                    {moduleName} Module
                  </h4>
                  <p className="text-xs text-slate-500">{modulePerms.length} permissions</p>
                </div>
                <div className="divide-y divide-slate-100">
                  {modulePerms.map((p) => (
                    <div key={p.id} className="flex items-center justify-between px-4 py-2.5 text-xs">
                      <div>
                        <span className="font-mono font-medium text-brand-900">{p.code}</span>
                      </div>
                      <Badge tone="neutral">
                        {p.action}
                      </Badge>
                    </div>
                  ))}
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Suspend / Reactivate Confirmation Modal */}
      <Modal
        open={!!targetUser && !!actionType}
        onClose={() => {
          setTargetUser(null);
          setActionType(null);
        }}
        title={actionType === 'suspend' ? 'Suspend User Access' : 'Reactivate User Account'}
        subtitle={`Target user: ${targetUser?.full_name} (${targetUser?.email})`}
      >
        <div className="space-y-4 py-2">
          {actionType === 'suspend' ? (
            <div className="rounded-lg border border-rose-200 bg-rose-50/70 p-4 text-xs text-rose-800">
              <div className="flex items-start gap-2.5">
                <ShieldAlert className="mt-0.5 shrink-0 text-rose-600" size={16} />
                <div>
                  <p className="font-semibold text-rose-900">Immediate access revocation</p>
                  <p className="mt-1 text-rose-700">
                    Suspending this account will immediately revoke all active sessions across web and mobile apps. The user will be unable to log in until explicitly reactivated.
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-600">
              Reactivating this account will restore access to the platform with all previous role assignments and scopes intact.
            </p>
          )}

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button
              variant="secondary"
              onClick={() => {
                setTargetUser(null);
                setActionType(null);
              }}
              type="button"
            >
              Cancel
            </Button>
            <Button
              variant={actionType === 'suspend' ? 'danger' : 'primary'}
              onClick={handleConfirmStatusAction}
              loading={actionSubmitting}
            >
              {actionType === 'suspend' ? 'Confirm Suspension' : 'Confirm Reactivation'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Manage Roles Modal */}
      <Modal
        open={!!roleUser}
        onClose={() => setRoleUser(null)}
        title="Manage User Roles"
        subtitle={`Assign or revoke roles for ${roleUser?.full_name} (${roleUser?.email})`}
      >
        {roleUser && (
          <div className="space-y-5">
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Current Role Assignments
              </h4>
              <div className="mt-2 divide-y divide-slate-100 rounded-lg border border-slate-200">
                {(userAssignmentsMap.get(roleUser.id) || []).length === 0 ? (
                  <p className="p-4 text-center text-xs text-slate-400">
                    No roles currently assigned to this user.
                  </p>
                ) : (
                  (userAssignmentsMap.get(roleUser.id) || []).map((assignment) => (
                    <div
                      key={assignment.id}
                      className="flex items-center justify-between px-3.5 py-2.5 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-brand-950">
                          {assignment.role_name || assignment.role}
                        </p>
                        <p className="text-[11px] text-slate-400">
                          {assignment.company_name || 'All Companies'}
                          {assignment.branch_name ? ` • Branch: ${assignment.branch_name}` : ''}
                          {assignment.valid_from ? ` • From: ${formatDate(assignment.valid_from, 'short')}` : ''}
                          {assignment.valid_to ? ` • To: ${formatDate(assignment.valid_to, 'short')}` : ' • Permanent'}
                        </p>
                      </div>
                      {canWriteUsers && (
                        <Button
                          variant="ghost"
                          size="xs"
                          className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                          icon={Trash2}
                          onClick={() => handleRemoveRole(assignment.id)}
                        >
                          Remove
                        </Button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>

            {canWriteUsers && (
              <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
                <h4 className="text-xs font-semibold text-brand-950">Assign New Role</h4>
                <div className="mt-3 space-y-3">
                  <Field label="Role" required>
                    <Select
                      value={selectedRoleId}
                      onChange={(e) => setSelectedRoleId(e.target.value)}
                      options={roles.map((r) => ({
                        label: `${r.name} (${r.code})`,
                        value: r.id,
                      }))}
                      placeholder="Select role to assign"
                    />
                  </Field>

                  <Field label="Branch Scope (optional)">
                    <Select
                      value={selectedBranchId}
                      onChange={(e) => setSelectedBranchId(e.target.value)}
                      options={branches.map((b) => ({
                        label: `${b.name} (${b.code})`,
                        value: b.id,
                      }))}
                      placeholder="All Branches (Company-wide)"
                    />
                  </Field>

                  <div className="grid grid-cols-2 gap-3">
                    <Field label="Valid From (optional)">
                      <Input
                        type="date"
                        value={validFrom}
                        onChange={(e) => setValidFrom(e.target.value)}
                      />
                    </Field>
                    <Field label="Valid To (optional)">
                      <Input
                        type="date"
                        value={validTo}
                        onChange={(e) => setValidTo(e.target.value)}
                      />
                    </Field>
                  </div>

                  <Button
                    variant="primary"
                    size="sm"
                    className="w-full"
                    disabled={!selectedRoleId}
                    loading={assigningRole}
                    onClick={handleAssignRole}
                  >
                    Assign Role
                  </Button>
                </div>
              </div>
            )}

            <div className="flex justify-end border-t border-slate-100 pt-3">
              <Button variant="secondary" onClick={() => setRoleUser(null)}>
                Close
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Role Details & Permissions Modal */}
      {viewingRole && (
        <Modal
          open={Boolean(viewingRole)}
          onClose={() => {
            setViewingRole(null);
            setPermSearch('');
          }}
          title={`Role: ${viewingRole.name}`}
          subtitle={`Code: ${viewingRole.code}`}
          size="lg"
        >
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3 text-xs border border-slate-200">
              <div className="flex items-center gap-2">
                <span className="text-slate-500 font-medium">Type:</span>
                <Badge tone={viewingRole.is_system ? 'neutral' : 'brand'}>
                  {viewingRole.is_system ? 'System Role' : 'Custom Role'}
                </Badge>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-slate-500 font-medium">Status:</span>
                <StatusBadge status={viewingRole.status} />
              </div>
              <div className="flex items-center gap-2">
                <span className="text-slate-500 font-medium">Permissions:</span>
                <span className="font-semibold text-brand-900">
                  {viewingRole.permissions?.length ?? 0} assigned
                </span>
              </div>
            </div>

            {viewingRole.code === 'super_admin' ? (
              <div className="rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs text-sky-800">
                The Super Administrator role inherently possesses all permissions across the platform and cannot be restricted.
              </div>
            ) : isSuperAdmin ? (
              <div className="rounded-lg border border-brand-200 bg-brand-50 p-3 text-xs text-brand-900 flex items-start gap-2">
                <Shield className="h-4 w-4 shrink-0 text-brand-600 mt-0.5" />
                <div>
                  <span className="font-semibold">Dynamic Permission Control (Super Admin):</span>
                  <p className="mt-0.5 text-brand-800">
                    Toggle permissions to grant or revoke access in real time. Maker-Checker separation and audit logging are enforced automatically.
                  </p>
                </div>
              </div>
            ) : viewingRole.is_system ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                System roles are governed by platform security policy. Contact a Super Administrator to adjust role permissions.
              </div>
            ) : null}

            <div>
              <div className="flex items-center justify-between mb-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  {isSuperAdmin && viewingRole.code !== 'super_admin' ? 'Permission Matrix' : 'Assigned Permissions'}
                </h4>
                <div className="w-48">
                  <Input
                    type="text"
                    placeholder="Filter permissions..."
                    value={permSearch}
                    onChange={(e) => setPermSearch(e.target.value)}
                    className="text-xs h-8"
                  />
                </div>
              </div>

              {groupedPermissions.length === 0 ? (
                <p className="text-xs text-slate-400 italic py-6 text-center">No matching permissions found.</p>
              ) : (
                <div className="max-h-96 overflow-y-auto rounded-lg border border-slate-200 p-3 bg-white space-y-4">
                  {groupedPermissions.map(([moduleName, perms]) => (
                    <div key={moduleName} className="border-b border-slate-100 pb-3 last:border-b-0">
                      <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                        {moduleName}
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {perms.map((p) => {
                          const isAssigned = viewingRole.code === 'super_admin' || (viewingRole.permissions || []).includes(p.code);
                          return (
                            <div
                              key={p.code}
                              className={cn(
                                "flex items-center justify-between p-2 rounded-md border text-xs transition-colors",
                                isAssigned
                                  ? "bg-slate-50/80 border-slate-200 text-slate-800"
                                  : "bg-white border-dashed border-slate-200 text-slate-400"
                              )}
                            >
                              <div className="min-w-0 pr-2">
                                <span className={cn("font-mono font-medium block truncate", isAssigned ? "text-slate-800" : "text-slate-400")}>
                                  {p.code}
                                </span>
                              </div>
                              {isSuperAdmin && viewingRole.code !== 'super_admin' ? (
                                <button
                                  type="button"
                                  disabled={togglingCode === p.code}
                                  onClick={() => handleTogglePermission(p.code, isAssigned)}
                                  className={cn(
                                    "relative inline-flex h-5 w-9 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-brand-500",
                                    isAssigned ? "bg-brand-600" : "bg-slate-200",
                                    togglingCode === p.code && "opacity-50 cursor-not-allowed"
                                  )}
                                  title={isAssigned ? "Click to Revoke" : "Click to Grant"}
                                >
                                  <span
                                    className={cn(
                                      "pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out",
                                      isAssigned ? "translate-x-4" : "translate-x-0"
                                    )}
                                  />
                                </button>
                              ) : (
                                <Badge tone={isAssigned ? 'brand' : 'neutral'}>
                                  {isAssigned ? 'Active' : 'Off'}
                                </Badge>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="flex justify-end pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setViewingRole(null);
                  setPermSearch('');
                }}
              >
                Close
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Temporary Password Modal */}
      {resetResult && (
        <Modal
          open={true}
          onClose={() => setResetResult(null)}
          title="Temporary Password Generated"
          subtitle={`A new temporary password has been generated for ${resetResult.email}.`}
        >
          <div className="space-y-4">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              <p className="font-semibold">Security Notice:</p>
              <p className="mt-0.5">
                This temporary password will only be shown once and is never stored in plaintext or audit logs. Please copy and share it securely with the user. They will be required to set their own password upon logging in.
              </p>
            </div>

            <Field label="Temporary Password">
              <div className="flex gap-2">
                <Input
                  readOnly
                  value={resetResult.tempPassword}
                  className="font-mono font-bold tracking-wider"
                />
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    navigator.clipboard.writeText(resetResult.tempPassword);
                    toast({
                      type: 'success',
                      title: 'Copied',
                      description: 'Temporary password copied to clipboard',
                    });
                  }}
                >
                  Copy
                </Button>
              </div>
            </Field>

            <div className="flex justify-end pt-2">
              <Button variant="primary" onClick={() => setResetResult(null)}>
                Done
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* New User Modal */}
      <NewUserModal
        open={showNew}
        onClose={() => setShowNew(false)}
        onCreated={() => loadData()}
      />
    </div>
  );
}
