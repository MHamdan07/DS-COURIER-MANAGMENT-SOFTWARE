import { useEffect, useState, useMemo } from 'react';
import { Plus, Edit2, Satellite, Radio } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { Field, Input, Select } from '@/components/ui/Field';
import { SearchInput } from '@/components/ui/SearchInput';
import { Toolbar } from '@/components/ui/Toolbar';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import {
  masterdataApi,
  extractResults,
  type TrackerDevice,
} from '@/lib/masterdataApi';
import { extractFieldErrors } from '@/lib/errorUtils';

const STATUS_CHOICES = [
  { label: 'Active', value: 'active' },
  { label: 'Inactive', value: 'inactive' },
];

export function TrackerDevicesTab() {
  const { can, user } = useAuth();
  const toast = useToast();
  const [devices, setDevices] = useState<TrackerDevice[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingDevice, setEditingDevice] = useState<TrackerDevice | null>(null);
  const [deviceId, setDeviceId] = useState('');
  const [provider, setProvider] = useState('');
  const [status, setStatus] = useState('active');
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [initialSnapshot, setInitialSnapshot] = useState<string>('');

  const canEdit = can('fleet:write');
  const companyId = user?.companies[0]?.id || '';

  const loadData = () => {
    setLoading(true);
    masterdataApi.trackerDevices
      .list()
      .then((res) => setDevices(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const openAdd = () => {
    setEditingDevice(null);
    setDeviceId('');
    setProvider('');
    setStatus('active');
    setInitialSnapshot(JSON.stringify({ deviceId: '', provider: '', status: 'active' }));
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (td: TrackerDevice) => {
    setEditingDevice(td);
    setDeviceId(td.device_id);
    const prov = td.provider || '';
    const st = td.status || 'active';
    setProvider(prov);
    setStatus(st);
    setInitialSnapshot(JSON.stringify({ deviceId: td.device_id, provider: prov, status: st }));
    setErrors({});
    setModalOpen(true);
  };

  const isDirty = useMemo(() => {
    if (!initialSnapshot) return false;
    return JSON.stringify({ deviceId, provider, status }) !== initialSnapshot;
  }, [deviceId, provider, status, initialSnapshot]);

  const handleCancel = () => {
    if (isDirty && !window.confirm('Discard changes?')) return;
    setModalOpen(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const newErrors: Record<string, string> = {};
    if (!deviceId.trim()) newErrors.device_id = 'Device ID is required';
    if (!provider.trim()) newErrors.provider = 'Provider name is required';

    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }

    setSubmitting(true);
    setErrors({});

    const payload = {
      company: companyId,
      device_id: deviceId.trim(),
      provider: provider.trim(),
      status: status as 'active' | 'inactive',
    };

    try {
      if (editingDevice) {
        await masterdataApi.trackerDevices.update(editingDevice.id, payload);
        toast({ type: 'success', title: 'Tracker device updated' });
      } else {
        await masterdataApi.trackerDevices.create(payload);
        toast({ type: 'success', title: 'Tracker device registered' });
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      const fieldErrors = extractFieldErrors(err);
      if (Object.keys(fieldErrors).length > 0) {
        setErrors(fieldErrors);
      } else {
        toast({
          type: 'error',
          title: 'Could not save tracker device',
          description: err instanceof Error ? err.message : undefined,
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = devices.filter(
    (d) =>
      d.device_id.toLowerCase().includes(search.toLowerCase()) ||
      d.provider?.toLowerCase().includes(search.toLowerCase()),
  );

  const columns: Column<TrackerDevice>[] = [
    {
      key: 'device_id',
      header: 'Device ID / Serial',
      render: (d) => (
        <div className="flex items-center gap-2">
          <Satellite size={14} className="text-brand-600" />
          <span className="font-mono text-xs font-semibold text-brand-950">{d.device_id}</span>
        </div>
      ),
    },
    {
      key: 'provider',
      header: 'Provider',
      render: (d) => (
        <div className="flex items-center gap-1.5 text-xs text-slate-700">
          <Radio size={13} className="text-slate-400" />
          {d.provider || '—'}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (d) => {
        const active = d.status === 'active';
        return <Badge tone={active ? 'success' : 'neutral'}>{active ? 'Active' : 'Inactive'}</Badge>;
      },
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (d) =>
        canEdit ? (
          <Button variant="ghost" size="sm" icon={Edit2} onClick={() => openEdit(d)}>
            Edit
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="space-y-4 py-2">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-brand-950">Tracker Devices (GPS / Telematics)</h2>
          <p className="text-xs text-slate-500">
            Hardware units paired with trucks and trailers for real-time tracking.
          </p>
        </div>
        {canEdit && (
          <Button variant="primary" size="sm" icon={Plus} onClick={openAdd}>
            Register Tracker Device
          </Button>
        )}
      </div>

      <Toolbar>
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search by device ID, provider..."
          className="sm:max-w-xs"
        />
      </Toolbar>

      <DataTable<TrackerDevice>
        columns={columns}
        data={filtered}
        keyField={(d) => d.id}
        loading={loading}
        emptyTitle="No tracker devices found"
        emptyDescription="Register GPS devices to enable live tracking and telemetry ingest."
      />

      <Modal
        open={modalOpen}
        onClose={handleCancel}
        dirty={isDirty}
        title={editingDevice ? 'Edit Tracker Device' : 'Register Tracker Device'}
        subtitle="Manage telematics hardware assignments and provider bindings."
        size="sm"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Device ID / IMEI / Serial" required error={errors.device_id}>
            <Input
              value={deviceId}
              onChange={(e) => setDeviceId(e.target.value)}
              placeholder="e.g. TRK-TEL-89021"
              error={!!errors.device_id}
            />
          </Field>

          <Field label="Provider / Telematics Vendor" required error={errors.provider}>
            <Input
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              placeholder="e.g. Geotab, Cartrack, or Teltonika"
              error={!!errors.provider}
            />
          </Field>

          <Field label="Status" required error={errors.status}>
            <Select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              options={STATUS_CHOICES}
            />
          </Field>

          <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" type="button" onClick={handleCancel}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              {editingDevice ? 'Save Changes' : 'Register Device'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
