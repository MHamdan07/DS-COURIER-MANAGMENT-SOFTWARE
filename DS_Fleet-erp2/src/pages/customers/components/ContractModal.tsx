import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { getCompanyToday } from '@/lib/format';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import {
  masterdataApi,
  type Contract,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

interface ContractModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (c: Contract) => void;
  customerId: string;
  companyId: string;
  contract?: Contract | null;
}

export function ContractModal({
  open,
  onClose,
  onSaved,
  customerId,
  companyId,
  contract,
}: ContractModalProps) {
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const [contractNo, setContractNo] = useState('');
  const [contractType, setContractType] = useState<'per_trip' | 'rental' | 'service_agreement'>('per_trip');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [status, setStatus] = useState<'draft' | 'active' | 'expired' | 'terminated'>('active');

  const [initialSnapshot, setInitialSnapshot] = useState('');

  useEffect(() => {
    if (!open) return;
    const initContractNo = contract?.contract_no || `CTR-${Math.floor(1000 + Math.random() * 9000)}`;
    const initContractType = (contract?.contract_type as any) || 'per_trip';
    const today = getCompanyToday();
    const initStartDate = contract?.start_date || today;
    const initEndDate = contract?.end_date || '';
    const initStatus = (contract?.status as any) || 'active';

    setContractNo(initContractNo);
    setContractType(initContractType);
    setStartDate(initStartDate);
    setEndDate(initEndDate);
    setStatus(initStatus);
    setErrors({});

    setInitialSnapshot(
      JSON.stringify({
        contractNo: initContractNo,
        contractType: initContractType,
        startDate: initStartDate,
        endDate: initEndDate,
        status: initStatus,
      })
    );
  }, [open, contract]);

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    const current = JSON.stringify({
      contractNo,
      contractType,
      startDate,
      endDate,
      status,
    });
    return current !== initialSnapshot;
  }, [contractNo, contractType, startDate, endDate, status, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    onClose();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const newErrors: Record<string, string> = {};

    if (!contractNo.trim()) newErrors.contract_no = 'Contract number is required';
    if (!startDate) newErrors.start_date = 'Start date is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      company: companyId,
      customer: customerId,
      contract_no: contractNo.trim(),
      contract_type: contractType,
      start_date: startDate,
      end_date: endDate || null,
      status: status,
    };

    try {
      let saved: Contract;
      if (contract) {
        saved = await masterdataApi.contracts.update(contract.id, payload);
        toast({ type: 'success', title: 'Contract updated', description: saved.contract_no });
      } else {
        saved = await masterdataApi.contracts.create(payload);
        toast({ type: 'success', title: 'Contract created', description: saved.contract_no });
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
          title: contract ? 'Could not update contract' : 'Could not create contract',
          description: err instanceof Error ? err.message : 'Action failed',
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
      title={contract ? 'Edit Contract' : 'New Commercial Contract'}
      subtitle="Establish transport terms, agreement validity, and billing rates."
      size="md"
    >
      <form id="contract-form" onSubmit={onSubmit} className="space-y-4" noValidate>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Contract Number" required error={errors.contract_no}>
            <Input
              value={contractNo}
              onChange={(e) => setContractNo(e.target.value)}
              placeholder="e.g. CTR-2026-081"
              error={!!errors.contract_no}
            />
          </Field>
          <Field label="Contract Type" required error={errors.contract_type}>
            <Select
              value={contractType}
              onChange={(e) => setContractType(e.target.value as any)}
              options={[
                { label: 'Per Trip Rate Agreement', value: 'per_trip' },
                { label: 'General Service Agreement', value: 'service_agreement' },
                { label: 'Dedicated Fleet Rental', value: 'rental' },
              ]}
            />
          </Field>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Start Date" required error={errors.start_date}>
            <Input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              error={!!errors.start_date}
            />
          </Field>
          <Field label="End Date" error={errors.end_date}>
            <Input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </Field>
        </div>

        <Field label="Contract Status" error={errors.status}>
          <Select
            value={status}
            onChange={(e) => setStatus(e.target.value as any)}
            options={[
              { label: 'Active', value: 'active' },
              { label: 'Draft', value: 'draft' },
              { label: 'Expired', value: 'expired' },
              { label: 'Terminated', value: 'terminated' },
            ]}
          />
        </Field>

        <div className="mt-6 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button variant="secondary" type="button" onClick={handleCancel}>
            Cancel
          </Button>
          <Button form="contract-form" type="submit" loading={submitting}>
            {contract ? 'Save Contract' : 'Create Contract'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
