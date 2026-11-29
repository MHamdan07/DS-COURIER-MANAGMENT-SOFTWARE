import { useEffect, useState, type FormEvent } from 'react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Textarea } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { ApiError } from '@/lib/apiClient';
import { toUTCFromCompanyTime, getCompanyDateTimeNow } from '@/lib/format';
import { useAuth } from '@/lib/auth';
import { crmApi } from '../crmApi';
import { ACTIVITY_TYPES, type ActivityType } from '../types';

export function ScheduleFollowupModal({
  open,
  onClose,
  leadId,
  customerId,
  onScheduled,
}: {
  open: boolean;
  onClose: () => void;
  leadId?: string;
  customerId?: string;
  onScheduled: () => void;
}) {
  const toast = useToast();
  const { user, can } = useAuth();
  const canManageAll = can('crm:manage_all');
  const [submitting, setSubmitting] = useState(false);
  const [subject, setSubject] = useState('');
  const [activityType, setActivityType] = useState<ActivityType>('Call');
  const [dueAt, setDueAt] = useState('');
  const [assignedTo, setAssignedTo] = useState('');
  const [users, setUsers] = useState<Array<{ id: string; name: string }>>([]);
  const [notes, setNotes] = useState('');

  useEffect(() => {
    if (open) {
      setDueAt(getCompanyDateTimeNow(1));
      if (user?.id) {
        setAssignedTo(user.id);
      }
      crmApi
        .getUsers()
        .then((items) => setUsers(items))
        .catch(() => {});
    }
  }, [open, user?.id]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!subject.trim()) return;

    setSubmitting(true);
    const payload: Record<string, unknown> = {
      subject: subject.trim(),
      activity_type: activityType,
      due_at: dueAt ? toUTCFromCompanyTime(dueAt) : null,
      assigned_to: assignedTo || user?.id,
      notes: notes.trim(),
    };
    if (leadId) payload.lead_id = leadId;
    if (customerId) payload.customer_id = customerId;

    try {
      await crmApi.createActivity(payload);
      toast({ type: 'success', title: 'Activity logged successfully' });
      setSubject('');
      setNotes('');
      setDueAt('');
      onScheduled();
      onClose();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not log activity',
        description: err instanceof ApiError ? err.message : 'An error occurred.',
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Log Follow-up / Activity"
      subtitle="Schedule a call, client meeting, site visit, or task."
      size="sm"
    >
      <form id="followup-form" onSubmit={onSubmit} className="space-y-4">
        <Field label="Subject / Topic" required>
          <Input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="e.g. Discuss rate sheet for Jebel Ali lane"
            required
          />
        </Field>

        <div className="grid grid-cols-2 gap-4">
          <Field label="Activity Type">
            <Select
              value={activityType}
              onChange={(e) => setActivityType(e.target.value as ActivityType)}
              options={ACTIVITY_TYPES.map((t) => ({ label: t, value: t }))}
            />
          </Field>

          <Field label="Assigned To">
            <Select
              value={assignedTo || user?.id || ''}
              onChange={(e) => setAssignedTo(e.target.value)}
              disabled={!canManageAll}
              options={
                users.length > 0
                  ? users.map((u) => ({ label: u.name, value: u.id }))
                  : [{ label: user?.name || 'Self', value: user?.id || '' }]
              }
            />
          </Field>
        </div>

        <Field label="Due Date / Time (PKT)">
          <Input
            type="datetime-local"
            value={dueAt}
            onChange={(e) => setDueAt(e.target.value)}
          />
        </Field>

        <Field label="Notes / Agenda">
          <Textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Key discussion points, client questions, commitments..."
            rows={3}
          />
        </Field>
      </form>

      <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-4">
        <Button variant="secondary" type="button" onClick={onClose}>
          Cancel
        </Button>
        <Button form="followup-form" type="submit" loading={submitting}>
          Save Activity
        </Button>
      </div>
    </Modal>
  );
}
