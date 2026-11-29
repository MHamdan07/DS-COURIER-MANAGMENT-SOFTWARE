import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import {
  masterdataApi,
  type Driver,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

interface DriverModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (d: Driver) => void;
  driver?: Driver | null;
}

export function DriverModal({ open, onClose, onSaved, driver }: DriverModalProps) {
  const { user } = useAuth();
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const companyId = user?.companies?.[0]?.id || '';
  const { branches, defaultBranchId } = useBranches(companyId);

  const [fullName, setFullName] = useState('');
  const [employeeCode, setEmployeeCode] = useState('');
  const [cnic, setCnic] = useState('');
  const [phone, setPhone] = useState('');
  const [address, setAddress] = useState('');
  const [status, setStatus] = useState('active');
  const [branchId, setBranchId] = useState('');

  const [initialSnapshot, setInitialSnapshot] = useState('');

  useEffect(() => {
    if (!open) return;

    const initFullName = driver?.full_name || '';
    const initEmployeeCode = driver?.employee_code || '';
    const initCnic = driver?.cnic || '';
    const initPhone = driver?.phone || '';
    const initAddress = driver?.address || '';
    const initStatus = (driver?.status as string) || 'active';
    const initBranchId = driver?.home_branch || branchId || defaultBranchId;

    setFullName(initFullName);
    setEmployeeCode(initEmployeeCode);
    setCnic(initCnic);
    setPhone(initPhone);
    setAddress(initAddress);
    setStatus(initStatus);
    if (initBranchId) setBranchId(initBranchId);
    setErrors({});

    setInitialSnapshot(
      JSON.stringify({
        fullName: initFullName,
        employeeCode: initEmployeeCode,
        cnic: initCnic,
        phone: initPhone,
        address: initAddress,
        status: initStatus,
        branchId: initBranchId,
      })
    );
  }, [open, driver, user]);

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({
      fullName,
      employeeCode,
      cnic,
      phone,
      address,
      status,
      branchId,
    });
    return current !== initialSnapshot;
  }, [fullName, employeeCode, phone, address, status, branchId, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    if (!fullName.trim()) newErrors.full_name = 'Full name is required';
    if (!employeeCode.trim()) newErrors.employee_code = 'Employee code is required';
    const effectiveBranch = branchId || branches[0]?.id;
    if (!effectiveBranch) newErrors.home_branch = 'Select home branch';
    const effectiveCompany = companyId || user?.companies[0]?.id;
    if (!effectiveCompany) newErrors.company = 'Company is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      company: effectiveCompany,
      home_branch: effectiveBranch,
      employee_code: employeeCode.trim(),
      full_name: fullName.trim(),
      cnic: cnic.trim() || null,
      phone: phone.trim() || null,
      address: address.trim() || null,
      status: status as any,
    };

    try {
      let saved: Driver;
      if (driver) {
        saved = await masterdataApi.drivers.update(driver.id, payload);
        toast({ type: 'success', title: 'Driver updated', description: saved.full_name });
      } else {
        saved = await masterdataApi.drivers.create(payload);
        toast({ type: 'success', title: 'Driver created', description: saved.full_name });
      }
      onSaved(saved);
      onClose();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: driver ? 'Could not update driver' : 'Could not add driver',
          description: err instanceof Error ? err.message : 'Please check your inputs.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={handleCancel}
      dirty={isDirty}
      title={driver ? `Edit Driver — ${driver.full_name}` : 'New Driver'}
      subtitle={driver ? 'Update driver contact and assignment records.' : 'Register a commercial driver in the system.'}
      size="md"
    >
      <form id="driver-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Full Name" required error={errors.full_name}>
            <Input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Tariq Mansoor"
              error={!!errors.full_name}
            />
          </Field>
          <Field label="Employee / Driver Code" required error={errors.employee_code}>
            <Input
              value={employeeCode}
              onChange={(e) => setEmployeeCode(e.target.value)}
              placeholder="e.g. DRV-1020"
              error={!!errors.employee_code}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Phone Number" error={errors.phone}>
            <Input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+92 300 1234567"
            />
          </Field>
          <Field label="CNIC / National ID" error={errors.cnic}>
            <Input
              value={cnic}
              onChange={(e) => setCnic(e.target.value)}
              placeholder="12345-1234567-1"
              error={!!errors.cnic}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Home Branch" required error={errors.home_branch}>
            <Select
              value={branchId || branches[0]?.id || ''}
              onChange={(e) => setBranchId(e.target.value)}
              options={branches.map((b) => ({ label: `${b.name} (${b.code})`, value: b.id }))}
              placeholder="Select branch"
            />
          </Field>
          <Field label="Status" error={errors.status}>
            <Select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              options={[
                { label: 'Active', value: 'active' },
                { label: 'Suspended', value: 'suspended' },
                { label: 'Left', value: 'left' },
              ]}
            />
          </Field>
        </div>

        <Field label="Address / Residence" error={errors.address}>
          <Input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="e.g. Sector I-9 Industrial Area, Islamabad"
          />
        </Field>

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button form="driver-form" type="submit" loading={submitting}>
            {driver ? 'Save Changes' : 'Add Driver'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export { DriverModal as NewDriverModal };
