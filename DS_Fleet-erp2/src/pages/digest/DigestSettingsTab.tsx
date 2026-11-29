import { useEffect, useState } from 'react';
import { Plus, Trash2, Save, AlertCircle, Clock, ShieldCheck, Mail, Sparkles } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Badge } from '@/components/ui/Badge';
import { useToast } from '@/components/ui/Toast';
import {
  digestApi,
  type DigestSettings,
  type DigestSettingsOptions,
} from '@/lib/digestApi';

interface DigestSettingsTabProps {
  onForbidden?: () => void;
}

export function DigestSettingsTab({ onForbidden }: DigestSettingsTabProps) {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [options, setOptions] = useState<DigestSettingsOptions | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [generalError, setGeneralError] = useState<string | null>(null);

  // Form state
  const [enabled, setEnabled] = useState(false);
  const [sendTime, setSendTime] = useState('07:30');
  const [timezoneStr, setTimezoneStr] = useState('Asia/Karachi');
  const [emailEnabled, setEmailEnabled] = useState(false);
  const [recipientRoles, setRecipientRoles] = useState<string[]>([]);
  const [features, setFeatures] = useState<Array<{ type: string; label: string }>>([]);

  useEffect(() => {
    let mounted = true;
    const ctrl = new AbortController();

    async function fetchData() {
      setLoading(true);
      setGeneralError(null);
      try {
        const [settingsData, optionsData] = await Promise.all([
          digestApi.getSettings(ctrl.signal),
          digestApi.getSettingsOptions(ctrl.signal),
        ]);

        if (!mounted) return;
        setOptions(optionsData);
        setEnabled(settingsData.enabled);
        setSendTime(settingsData.send_time || '07:30');
        setTimezoneStr(settingsData.timezone || 'Asia/Karachi');
        setEmailEnabled(settingsData.email_enabled);
        setRecipientRoles(settingsData.recipient_roles || []);

        const featEntries = Object.entries(settingsData.unavailable_feature_types || {}).map(
          ([type, label]) => ({ type, label })
        );
        setFeatures(featEntries);
      } catch (err: any) {
        if (!mounted || err?.name === 'AbortError') return;
        if (err?.status === 403) {
          onForbidden?.();
          return;
        }
        setGeneralError(err?.message || 'Failed to load digest settings.');
      } finally {
        if (mounted) setLoading(false);
      }
    }

    void fetchData();
    return () => {
      mounted = false;
      ctrl.abort();
    };
  }, [onForbidden]);

  const handleToggleRole = (roleCode: string) => {
    setRecipientRoles((prev) =>
      prev.includes(roleCode) ? prev.filter((r) => r !== roleCode) : [...prev, roleCode]
    );
  };

  const handleAddFeature = () => {
    const defaultType = options?.exception_types?.[0]?.value || 'expense_missing_receipt';
    setFeatures((prev) => [...prev, { type: defaultType, label: '' }]);
  };

  const handleRemoveFeature = (idx: number) => {
    setFeatures((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleFeatureChange = (idx: number, field: 'type' | 'label', val: string) => {
    setFeatures((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], [field]: val };
      return next;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFieldErrors({});
    setGeneralError(null);

    // Build feature dictionary
    const unavailableDict: Record<string, string> = {};
    for (const f of features) {
      if (f.type.trim()) {
        unavailableDict[f.type.trim()] = f.label;
      }
    }

    const payload: Partial<DigestSettings> = {
      enabled,
      send_time: sendTime,
      timezone: timezoneStr,
      email_enabled: emailEnabled,
      recipient_roles: recipientRoles,
      unavailable_feature_types: unavailableDict,
    };

    try {
      const updated = await digestApi.updateSettings(payload);
      setEnabled(updated.enabled);
      setSendTime(updated.send_time || '07:30');
      setEmailEnabled(updated.email_enabled);
      setRecipientRoles(updated.recipient_roles || []);
      const updatedFeatures = Object.entries(updated.unavailable_feature_types || {}).map(
        ([type, label]) => ({ type, label })
      );
      setFeatures(updatedFeatures);

      toast({
        type: 'success',
        title: 'Settings saved',
        description: 'Daily digest settings have been updated successfully.',
      });
    } catch (err: any) {
      if (err?.status === 400 && err?.details) {
        const errors: Record<string, string> = {};
        for (const [key, val] of Object.entries(err.details)) {
          errors[key] = Array.isArray(val) ? String(val[0]) : String(val);
        }
        setFieldErrors(errors);
        toast({
          type: 'error',
          title: 'Validation failed',
          description: 'Please review the highlighted errors on the form.',
        });
      } else {
        setGeneralError(err?.message || 'Failed to save digest settings.');
        toast({
          type: 'error',
          title: 'Save failed',
          description: err?.message || 'An error occurred while saving.',
        });
      }
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4 py-8">
        <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
        <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="mx-auto max-w-4xl space-y-6 pb-12 pt-2">
      {generalError && (
        <div className="flex items-center gap-2.5 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertCircle size={17} className="shrink-0 text-rose-600" />
          <span>{generalError}</span>
        </div>
      )}

      {/* Main Execution Settings */}
      <Card className="p-6">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <Clock size={18} className="text-brand-600" />
          Generation & Schedule
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          Controls automated daily digest generation time and schedule status for this company.
        </p>

        <div className="mt-5 grid grid-cols-1 gap-6 sm:grid-cols-2">
          {/* Enabled Toggle */}
          <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div>
              <p className="text-sm font-medium text-slate-800">Digest Generation</p>
              <p className="text-xs text-slate-500">Enable automated daily generation</p>
            </div>
            <label className="relative inline-flex cursor-pointer items-center">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
                className="peer sr-only"
              />
              <div className="peer h-6 w-11 rounded-full bg-slate-300 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-brand-600 peer-checked:after:translate-x-full peer-focus:outline-none" />
            </label>
          </div>

          {/* Send Time */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
              Send / Generation Time
            </label>
            <input
              type="time"
              value={sendTime}
              onChange={(e) => setSendTime(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
            />
            {fieldErrors.send_time && (
              <p className="mt-1 text-xs text-rose-600">{fieldErrors.send_time}</p>
            )}
          </div>

          {/* Timezone (Read-only) */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
              Timezone
            </label>
            <div className="mt-1.5 flex items-center justify-between rounded-lg border border-slate-200 bg-slate-100/70 px-3 py-2 text-sm text-slate-700">
              <span>{timezoneStr}</span>
              <Badge tone="neutral" className="text-[11px]">
                Read-only
              </Badge>
            </div>
            <p className="mt-1 text-[11px] text-slate-400">Fixed to company operating timezone.</p>
          </div>
        </div>
      </Card>

      {/* Email Delivery Settings */}
      <Card className="p-6">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <Mail size={18} className="text-brand-600" />
          Email Delivery
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          Configure branch-wise daily email summaries and recipient authorization roles.
        </p>

        <div className="mt-5 space-y-5">
          {/* Email Enabled Toggle */}
          <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div>
              <p className="text-sm font-medium text-slate-800">Email Delivery Status</p>
              <p className="text-xs text-slate-500">Send branch digests automatically via SMTP</p>
            </div>
            <label className="relative inline-flex cursor-pointer items-center">
              <input
                type="checkbox"
                checked={emailEnabled}
                onChange={(e) => setEmailEnabled(e.target.checked)}
                className="peer sr-only"
              />
              <div className="peer h-6 w-11 rounded-full bg-slate-300 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-emerald-600 peer-checked:after:translate-x-full peer-focus:outline-none" />
            </label>
          </div>

          {/* Recipient Roles */}
          <div>
            <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-700">
              <ShieldCheck size={14} className="text-slate-500" />
              Recipient Roles
            </label>
            <p className="mt-0.5 text-xs text-slate-500">
              Active users with these roles will receive branch digests matching their branch scope.
            </p>

            <div className="mt-2.5 flex flex-wrap gap-2">
              {options?.roles?.map((role) => {
                const isSelected = recipientRoles.includes(role.code);
                return (
                  <button
                    key={role.code}
                    type="button"
                    onClick={() => handleToggleRole(role.code)}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                      isSelected
                        ? 'border-brand-600 bg-brand-50 text-brand-700'
                        : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    <span>{role.name}</span>
                    <span className="text-[10px] text-slate-400">({role.code})</span>
                  </button>
                );
              })}
            </div>
            {fieldErrors.recipient_roles && (
              <p className="mt-1 text-xs text-rose-600">{fieldErrors.recipient_roles}</p>
            )}
          </div>
        </div>
      </Card>

      {/* Feature Not Available Configuration */}
      <Card className="p-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <Sparkles size={18} className="text-brand-600" />
              &quot;Feature Not Available&quot; Exceptions
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Excludes system or WIP exception types from operational counts and highlights them as informative notes.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleAddFeature}
            className="flex items-center gap-1 self-start sm:self-auto"
          >
            <Plus size={14} />
            <span>Add Rule</span>
          </Button>
        </div>

        <div className="mt-4 space-y-3">
          {features.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 py-6 text-center text-xs text-slate-500">
              No feature exclusions configured. All detected exceptions will count operationally.
            </div>
          ) : (
            features.map((f, idx) => (
              <div
                key={idx}
                className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-slate-50/50 p-3 sm:flex-row sm:items-center"
              >
                <div className="w-full sm:w-1/3">
                  <select
                    value={f.type}
                    onChange={(e) => handleFeatureChange(idx, 'type', e.target.value)}
                    className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-brand-500 focus:outline-none"
                  >
                    {options?.exception_types?.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label} ({t.value})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex-1">
                  <input
                    type="text"
                    value={f.label}
                    placeholder="User-facing label (e.g. Receipt upload not available yet)"
                    onChange={(e) => handleFeatureChange(idx, 'label', e.target.value)}
                    className="w-full rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none"
                  />
                </div>

                <button
                  type="button"
                  onClick={() => handleRemoveFeature(idx)}
                  className="self-end sm:self-auto rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 transition-colors"
                  title="Remove rule"
                >
                  <Trash2 size={16} />
                </button>
              </div>
            ))
          )}
        </div>
        {fieldErrors.unavailable_feature_types && (
          <p className="mt-2 text-xs text-rose-600">{fieldErrors.unavailable_feature_types}</p>
        )}
      </Card>

      {/* Save Action */}
      <div className="flex justify-end pt-2">
        <Button type="submit" disabled={saving} className="flex items-center gap-2">
          <Save size={16} />
          <span>{saving ? 'Saving...' : 'Save Settings'}</span>
        </Button>
      </div>
    </form>
  );
}
