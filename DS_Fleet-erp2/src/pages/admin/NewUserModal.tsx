import { useEffect, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { ApiError } from '@/lib/apiClient';
import {
  adminApi,
  extractResults,
  type PlatformRole,
  type Department,
  type Branch,
} from '@/lib/adminApi';

export function NewUserModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const toast = useToast();
  const { currentCompany, companies } = useAuth();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const [roles, setRoles] = useState<PlatformRole[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);

  useEffect(() => {
    if (!open) return;
    adminApi.roles
      .list()
      .then((res) => setRoles(extractResults(res)))
      .catch(() => {});

    adminApi.departments
      .list()
      .then((res) => setDepartments(extractResults(res)))
      .catch(() => {});

    adminApi.branches
      .list()
      .then((res) => setBranches(extractResults(res)))
      .catch(() => {});
  }, [open]);

  const [useTempPassword, setUseTempPassword] = useState(false);
  const [tempPassword, setTempPassword] = useState('');

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setErrors({});

    const fd = new FormData(e.currentTarget);
    const email = String(fd.get('email') ?? '').trim();
    const fullName = String(fd.get('full_name') ?? '').trim();
    const phone = String(fd.get('phone') ?? '').trim();
    const roleId = String(fd.get('role') ?? '').trim();
    const departmentId = String(fd.get('department') ?? '').trim();
    const branchId = String(fd.get('branch') ?? '').trim();
    const companyId = String(fd.get('company') ?? '').trim() || currentCompany?.id || companies[0]?.id;

    if (!email || !fullName) {
      setErrors({
        email: !email ? 'Email is required' : '',
        full_name: !fullName ? 'Full name is required' : '',
      });
      setSubmitting(false);
      return;
    }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(email)) {
      setErrors({
        email: 'Please enter a valid email address (e.g. name@domain.com)',
      });
      setSubmitting(false);
      return;
    }

    if (useTempPassword && (!tempPassword || tempPassword.length < 8)) {
      setErrors({
        temp_password: 'Temporary password must be at least 8 characters.',
      });
      setSubmitting(false);
      return;
    }

    if (phone) {
      const cleanPhone = phone.replace(/[\s-]/g, '');
      if (!cleanPhone.startsWith('+')) {
        setErrors({ phone: "Phone number must be in E.164 format starting with '+' (e.g., +92 300 1234567)." });
        setSubmitting(false);
        return;
      }
      if (cleanPhone.startsWith('+92')) {
        const after = cleanPhone.slice(3);
        if (!/^\d{9,10}$/.test(after)) {
          setErrors({ phone: 'Pakistan phone numbers (+92) must have 9 or 10 digits after country code (e.g., +92 300 1234567).' });
          setSubmitting(false);
          return;
        }
      } else if (!/^\+[1-9]\d{6,14}$/.test(cleanPhone)) {
        setErrors({ phone: "Phone number must be in valid E.164 format starting with '+' (e.g., +92 300 1234567)." });
        setSubmitting(false);
        return;
      }
    }

    try {
      const res = await adminApi.users.invite({
        email,
        full_name: fullName,
        phone: phone || undefined,
        department: departmentId || undefined,
        company: companyId || undefined,
        roles: roleId ? [roleId] : [],
        role_assignments: roleId
          ? [{ role_id: roleId, branch_id: branchId || undefined }]
          : undefined,
        temp_password: useTempPassword && tempPassword ? tempPassword : undefined,
      });

      toast({
        type: 'success',
        title: 'User created & invited',
        description: `${res.full_name} (${res.email})`,
      });
      onCreated();
      onClose();
    } catch (err) {
      const errStatus = (err as any)?.status;
      const errMsg = (err as any)?.message || String(err);

      if (errStatus === 429 || errMsg.includes('429') || errMsg.toLowerCase().includes('rate limit')) {
        toast({
          type: 'error',
          title: 'Rate Limit Reached (429)',
          description: 'Too many requests. Please wait a moment before sending another invite.',
        });
        setErrors({ email: 'Rate limit exceeded (429). Please wait a moment and try again.' });
      } else if (errStatus === 409 || errMsg.toLowerCase().includes('already exists') || errMsg.toLowerCase().includes('already registered')) {
        setErrors({ email: 'A user with this email address already exists.' });
        toast({
          type: 'error',
          title: 'User Already Exists',
          description: 'A user with this email address is already registered in the system.',
        });
      } else if (err instanceof ApiError && err.details && typeof err.details === 'object') {
        const fieldErrors: Record<string, string> = {};
        for (const [k, v] of Object.entries(err.details)) {
          fieldErrors[k] = Array.isArray(v) ? v.join(', ') : String(v);
        }
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: 'Could not create user',
          description: err instanceof ApiError ? err.message : 'An unexpected error occurred.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  const roleOptions = roles.map((r) => ({
    label: `${r.name} (${r.code})`,
    value: r.id,
  }));

  const deptOptions = departments
    .filter((d) => d.status === 'active')
    .map((d) => ({
      label: d.name,
      value: d.id,
    }));

  const branchOptions = branches.map((b) => ({
    label: `${b.name} (${b.code})`,
    value: b.id,
  }));

  const companyOptions = companies.map((c) => ({
    label: c.name,
    value: c.id,
  }));

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Invite New User"
      subtitle="Creates a platform account and assigns roles, company scope, and department."
    >
      <form id="new-user-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        <Field label="Full name" required error={errors.full_name}>
          <Input name="full_name" placeholder="e.g. Tariq Mansoor" required error={!!errors.full_name} />
        </Field>

        <Field label="Email" required error={errors.email}>
          <Input name="email" type="email" placeholder="e.g. t.mansoor@momentumlogistics.com" required error={!!errors.email} />
        </Field>

        <Field label="Phone number" error={errors.phone}>
          <Input name="phone" placeholder="+92 300 1234567" error={!!errors.phone} />
        </Field>

        {companyOptions.length > 1 && (
          <Field label="Company" required error={errors.company}>
            <Select
              name="company"
              defaultValue={currentCompany?.id || companies[0]?.id}
              options={companyOptions}
              placeholder="Select company"
            />
          </Field>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Department" error={errors.department}>
            <Select
              name="department"
              options={deptOptions}
              placeholder="Select department (optional)"
            />
          </Field>

          <Field label="Home Branch" error={errors.branch}>
            <Select
              name="branch"
              options={branchOptions}
              placeholder="Select branch (optional)"
            />
          </Field>
        </div>

        <Field label="Role assignment" required error={errors.roles || errors.role}>
          <Select
            name="role"
            required
            options={roleOptions}
            placeholder="Select primary role"
          />
        </Field>

        <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-3">
          <label className="flex items-center gap-2 cursor-pointer text-xs font-semibold text-slate-700">
            <input
              type="checkbox"
              checked={useTempPassword}
              onChange={(e) => setUseTempPassword(e.target.checked)}
              className="rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            <span>Create with temporary password</span>
          </label>
          {useTempPassword && (
            <div className="space-y-2 pt-1 border-t border-slate-200">
              <Field
                label="Temporary Password"
                required
                hint="Forced password change is enabled. User will be required to set a new password on their first login."
                error={errors.temp_password}
              >
                <Input
                  type="password"
                  value={tempPassword}
                  onChange={(e) => setTempPassword(e.target.value)}
                  placeholder="Min 8 characters (e.g. Momentum@2026!)"
                  error={!!errors.temp_password}
                />
              </Field>
            </div>
          )}
        </div>
      </form>

      <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-4">
        <Button variant="secondary" onClick={onClose} type="button">
          Cancel
        </Button>
        <Button form="new-user-form" type="submit" loading={submitting}>
          Invite User
        </Button>
      </div>
    </Modal>
  );
}
