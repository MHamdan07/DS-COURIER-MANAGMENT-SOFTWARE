import { useEffect, useState } from 'react';
import { Layers, ShieldCheck, Sliders } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { adminApi, extractResults, type Setting } from '@/lib/adminApi';
import { ApiError } from '@/lib/apiClient';

export function SystemParametersTab() {
  const { can, user, isCrmEnabled, refresh } = useAuth();
  const toast = useToast();
  const [settings, setSettings] = useState<Setting[]>([]);
  const [, setLoading] = useState(true);

  const canManageModules = can('platform:modules');
  const isSuperAdmin = Boolean(user?.roles?.includes('super_admin') || user?.role === 'super_admin');
  const [togglingCrm, setTogglingCrm] = useState(false);
  const [requirePasswordChange, setRequirePasswordChange] = useState(true);
  const [togglingPasswordReq, setTogglingPasswordReq] = useState(false);

  const loadData = () => {
    setLoading(true);
    adminApi.settings
      .list()
      .then((res) => setSettings(extractResults(res)))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
    if (isSuperAdmin) {
      adminApi.systemParameters
        .getRequirePasswordChange()
        .then((res) => setRequirePasswordChange(res.required))
        .catch(() => {});
    }
  }, [isSuperAdmin]);

  const handleToggleRequirePasswordChange = async () => {
    setTogglingPasswordReq(true);
    try {
      const targetState = !requirePasswordChange;
      const res = await adminApi.systemParameters.toggleRequirePasswordChange(targetState);
      setRequirePasswordChange(res.required);
      toast({
        type: 'success',
        title: targetState ? 'Password Change Enforced' : 'Password Change Optional',
        description: targetState
          ? 'Temporary password users must change their password on first login.'
          : 'Temporary password users are not required to change their password on first login.',
      });
    } catch (err) {
      toast({
        type: 'error',
        title: 'Update failed',
        description: err instanceof ApiError ? err.message : 'Could not change password setting.',
      });
    } finally {
      setTogglingPasswordReq(false);
    }
  };

  const handleToggleCrm = async () => {
    setTogglingCrm(true);
    try {
      const targetState = !isCrmEnabled;
      await adminApi.modules.toggleCrm(targetState);
      await refresh();
      toast({
        type: 'success',
        title: targetState ? 'CRM Module Enabled' : 'CRM Module Disabled',
        description: targetState
          ? 'CRM navigation, pipeline and Customer 360° views are now active.'
          : 'CRM navigation, API endpoints and Customer 360° views are now inactive.',
      });
      loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Module toggle failed',
        description: err instanceof ApiError ? err.message : 'Could not change CRM module status.',
      });
    } finally {
      setTogglingCrm(false);
    }
  };

  const getSettingString = (key: string, fallback: string) => {
    const item =
      settings.find((s) => s.company && s.setting_key === key) ||
      settings.find((s) => !s.company && s.setting_key === key);
    if (!item) return fallback;
    const v = item.setting_value;
    return typeof v === 'string' ? v : typeof v === 'object' ? JSON.stringify(v) : String(v);
  };

  const effectiveCurrency = getSettingString('currency_code', 'PKR');
  const effectiveTimezone = getSettingString('timezone', 'Asia/Karachi');
  const effectiveDateFormat = getSettingString('date_format', 'DD/MM/YYYY');

  return (
    <div className="space-y-4">
      {canManageModules && (
        <Card className="p-5 border-brand-200 bg-brand-50/20">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <Layers size={16} className="text-brand-700" />
                <h4 className="font-semibold text-brand-950 text-sm">System Modules</h4>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Enable or disable system modules on demand. Changes apply across the entire application immediately.
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs font-medium text-slate-700">
                CRM Module:{' '}
                <strong className={isCrmEnabled ? 'text-emerald-700' : 'text-slate-500'}>
                  {isCrmEnabled ? 'Enabled' : 'Disabled'}
                </strong>
              </span>
              <Button
                variant={isCrmEnabled ? 'outline' : 'primary'}
                size="sm"
                loading={togglingCrm}
                onClick={handleToggleCrm}
              >
                {isCrmEnabled ? 'Disable CRM' : 'Enable CRM'}
              </Button>
            </div>
          </div>
        </Card>
      )}

      {isSuperAdmin && (
        <Card className="p-5 border-slate-200 bg-slate-50/50">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <ShieldCheck size={16} className="text-brand-700" />
                <h4 className="font-semibold text-brand-950 text-sm">Security & Authentication</h4>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Configure login and password security policies for staff and external users.
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs font-medium text-slate-700">
                Require password change on first login:{' '}
                <strong className={requirePasswordChange ? 'text-emerald-700' : 'text-slate-500'}>
                  {requirePasswordChange ? 'Enabled' : 'Disabled'}
                </strong>
              </span>
              <Button
                variant={requirePasswordChange ? 'outline' : 'primary'}
                size="sm"
                loading={togglingPasswordReq}
                onClick={handleToggleRequirePasswordChange}
              >
                {requirePasswordChange ? 'Disable' : 'Enable'}
              </Button>
            </div>
          </div>
        </Card>
      )}

      <Card className="p-5 border-slate-200">
        <div className="flex items-center gap-2 mb-3">
          <Sliders size={16} className="text-brand-700" />
          <h4 className="font-semibold text-brand-950 text-sm">Effective Platform Settings</h4>
        </div>
        <p className="text-xs text-slate-500 mb-4">
          Core localization and formatting defaults applied system-wide across all accounting and operational transactions.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 block">Base Currency</span>
            <span className="text-base font-bold font-mono text-brand-950 mt-1 block">{effectiveCurrency}</span>
            <span className="text-[11px] text-slate-500 mt-0.5 block">Pakistani Rupee</span>
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 block">Standard Timezone</span>
            <span className="text-base font-bold font-mono text-brand-950 mt-1 block">{effectiveTimezone}</span>
            <span className="text-[11px] text-slate-500 mt-0.5 block">Pakistan Standard Time (PKT, UTC+5)</span>
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 block">Date Format</span>
            <span className="text-base font-bold font-mono text-brand-950 mt-1 block">{effectiveDateFormat}</span>
            <span className="text-[11px] text-slate-500 mt-0.5 block">Day / Month / Year</span>
          </div>
        </div>
      </Card>
    </div>
  );
}
