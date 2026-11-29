import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Bell, Calendar, ChevronDown, LogOut, Plus, Search, Settings } from 'lucide-react';
import { opsApi, type AlertItem } from '@/lib/opsApi';
import { Avatar } from '@/components/ui/Avatar';
import { StatusBadge } from '@/components/ui/Badge';
import { cn, formatDateTime, formatHeaderDateTime, timeAgo } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import { GlobalSearch } from './GlobalSearch';
import { useAutoRefresh } from '@/lib/useAutoRefresh';

import type { Permission } from '@/lib/auth';

const QUICK_ACTIONS: Array<{ label: string; to: string; permission?: Permission }> = [
  { label: '+ New RRR (Rate Request)', to: '/app/rrr/new', permission: 'rrr:write' },
  { label: '+ New Dispatch Trip', to: '/app/dispatch', permission: 'dispatch:write' },
  { label: '+ New Customer', to: '/app/customers?new=true', permission: 'customers:create' },
  { label: '+ New Vehicle', to: '/app/fleet/vehicles?new=true', permission: 'fleet:write' },
  { label: '+ New Driver', to: '/app/fleet/drivers?new=true', permission: 'drivers:write' },
  { label: '+ New Commercial Invoice', to: '/app/finance/invoices?new=true', permission: 'billing:write' },
  { label: '+ New Expense Claim', to: '/app/finance/expenses?new=true', permission: 'expenses:write' },
  { label: '+ New Maintenance Job Card', to: '/app/maintenance?new=true', permission: 'maintenance:write' },
  { label: '+ New Lead', to: '/app/crm/leads?new=true', permission: 'crm:write' },
  { label: '+ New Follow-up', to: '/app/crm/followups?new=true', permission: 'crm:write' },
];

export function Header() {
  const { user, logout, can } = useAuth();
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [now, setNow] = useState(new Date());
  const [unread, setUnread] = useState(0);
  const [recentAlerts, setRecentAlerts] = useState<AlertItem[]>([]);
  const navigate = useNavigate();

  const availableQuickActions = useMemo(() => {
    return QUICK_ACTIONS.filter((a) => {
      if (!a.permission) return true;
      if (a.to.includes('customers')) {
        return can('customers:create') || can('customers:write');
      }
      if (a.to.includes('expenses')) {
        return can('expenses:write');
      }
      return can(a.permission);
    });
  }, [can]);

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30000);
    return () => clearInterval(t);
  }, []);

  const fetchAlerts = () => {
    opsApi.alerts.list({ limit: 6 }).then((res) => setRecentAlerts(res.items)).catch(() => {});
    opsApi.alerts.list({ unread: 'true', limit: 1 }).then((res) => setUnread(res.total)).catch(() => {});
  };

  useEffect(() => {
    fetchAlerts();
    const handleUpdate = () => fetchAlerts();
    window.addEventListener('notifications-updated', handleUpdate);
    return () => window.removeEventListener('notifications-updated', handleUpdate);
  }, []);

  // Auto-refresh: 30s background polling for notification bell alerts, refetch on window focus
  useAutoRefresh({
    onRefresh: fetchAlerts,
    intervalMs: 30000,
  });

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setSearchOpen(true);
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-4 border-b border-slate-200/80 bg-white/85 px-5 shadow-[0_1px_0_rgb(15_30_60_/_0.02)] backdrop-blur-xl sm:px-6">
      <button
        onClick={() => setSearchOpen(true)}
        className="flex h-9 w-full max-w-sm items-center gap-2.5 rounded-lg border border-slate-200 bg-slate-50/80 px-3 text-slate-400 shadow-xs transition-[background-color,border-color,box-shadow] duration-200 hover:border-brand-200 hover:bg-white hover:shadow-card"
      >
        <Search size={15} />
        <span className="text-[13px]">Search RRR, jobs, trips, vehicles...</span>
        <kbd className="ml-auto rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-400">Ctrl K</kbd>
      </button>

      <div className="ml-auto flex items-center gap-2">
        {(() => {
          const { dateStr, timeStr } = formatHeaderDateTime(now);
          return (
            <div className="mr-2 hidden items-center gap-1.5 text-xs text-slate-500 xl:flex">
              <Calendar size={14} />
              {dateStr}
              <span className="mx-1 text-slate-300">•</span>
              {timeStr}
            </div>
          );
        })()}

        {availableQuickActions.length > 0 && (
          <div className="relative">
            <button
              onClick={() => setQuickOpen((o) => !o)}
              className="flex h-9 items-center gap-1.5 rounded-lg bg-brand-800 px-3 text-[13px] font-medium text-white shadow-xs transition-[background-color,box-shadow,transform] duration-200 hover:-translate-y-px hover:bg-brand-900 hover:shadow-card active:translate-y-0"
            >
              <Plus size={15} />
              <span className="hidden sm:inline">New</span>
              <ChevronDown size={13} className={cn('transition-transform', quickOpen && 'rotate-180')} />
            </button>
            <Menu open={quickOpen} onClose={() => setQuickOpen(false)}>
              {availableQuickActions.map((a) => (
                <button
                  key={a.label}
                  onClick={() => { navigate(a.to); setQuickOpen(false); }}
                  className="flex w-full items-center px-3 py-2 text-left text-[13px] text-slate-700 transition-colors hover:bg-slate-50"
                >
                  {a.label}
                </button>
              ))}
            </Menu>
          </div>
        )}

        <div className="relative">
          <button
            onClick={() => setNotifOpen((o) => !o)}
            className="relative flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition-[background-color,color,transform] duration-200 hover:bg-brand-50 hover:text-brand-800"
          >
            <Bell size={17} />
            {unread > 0 && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-rose-500 ring-2 ring-white animate-soft-pulse" />}
          </button>
          <Menu open={notifOpen} onClose={() => setNotifOpen(false)} width="w-80">
            <div className="flex items-center justify-between px-3 py-2">
              <p className="text-[13px] font-semibold text-brand-950">Notifications</p>
              <button onClick={() => { navigate('/app/alerts'); setNotifOpen(false); }} className="text-xs font-medium text-brand-700 hover:underline">View all</button>
            </div>
            <div className="max-h-80 overflow-y-auto border-t border-slate-100">
              {recentAlerts.length === 0 && <p className="px-3 py-4 text-center text-xs text-slate-400">No notifications yet.</p>}
              {recentAlerts.map((a) => {
                const getDocLink = () => {
                  const type = (a.entityType || '').toLowerCase();
                  if (type.includes('approval_rule')) return '/app/admin/settings?tab=approval-rules';
                  if (type.includes('trip') && a.entityRef) return `/app/trips/${a.entityRef}`;
                  if (type.includes('vehicle') && a.entityRef) return `/app/fleet/vehicles/${a.entityRef}`;
                  if (type.includes('driver') && a.entityRef) return `/app/fleet/drivers/${a.entityRef}`;
                  if (type.includes('invoice') && a.entityRef) return `/app/finance/invoices/${a.entityRef}`;
                  if (type.includes('expense')) return `/app/finance/expenses`;
                  if (type.includes('rrr') && a.entityRef) return `/app/rrr/${a.entityRef}`;
                  if (type.includes('job')) return `/app/jobs`;
                  if (type.includes('approval') || (a.title && a.title.toLowerCase().includes('approval'))) return `/app/approvals`;
                  return '/app/alerts';
                };

                const handleClick = async () => {
                  if (!a.read) {
                    await opsApi.alerts.markRead(a.id);
                    setUnread((u) => Math.max(0, u - 1));
                    setRecentAlerts((prev) => prev.map((item) => (item.id === a.id ? { ...item, read: true } : item)));
                    window.dispatchEvent(new CustomEvent('notifications-updated'));
                  }
                  setNotifOpen(false);
                  navigate(getDocLink());
                };

                return (
                  <button
                    key={a.id}
                    onClick={handleClick}
                    className="flex w-full text-left gap-2.5 border-b border-slate-50 px-3 py-2.5 last:border-0 hover:bg-slate-50 transition-colors"
                  >
                    <StatusBadge status={a.severity} dot={false} className="mt-0.5 shrink-0" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <p className={cn("truncate text-[12.5px] font-medium", !a.read ? "text-brand-950 font-semibold" : "text-slate-600")}>
                          {a.title}
                        </p>
                        {!a.read && <span className="h-1.5 w-1.5 rounded-full bg-brand-600 shrink-0" />}
                      </div>
                      {a.description && <p className="mt-0.5 line-clamp-1 text-[11.5px] text-slate-500">{a.description}</p>}
                      <p className="mt-0.5 text-[10.5px] text-slate-400">{timeAgo(a.createdAt)}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </Menu>
        </div>

        <div className="relative">
          <button onClick={() => setProfileOpen((o) => !o)} className="flex items-center gap-2 rounded-lg py-1 pl-1 pr-2 transition-colors duration-200 hover:bg-brand-50">
            <Avatar name={user?.name ?? 'User'} color="#0b475b" size="sm" />
            <div className="hidden text-left leading-tight xl:block">
              <p className="text-[12.5px] font-semibold text-brand-950">{user?.name ?? 'User'}</p>
              <p className="text-[11px] text-slate-400 capitalize">
                {user?.roles?.length ? user.roles.join(', ').replace(/_/g, ' ') : (user?.role?.replace(/_/g, ' ') ?? '—')}
              </p>
            </div>
            <ChevronDown size={13} className="text-slate-400" />
          </button>
          <Menu open={profileOpen} onClose={() => setProfileOpen(false)} width="w-56">
            <div className="border-b border-slate-100 px-3 py-2.5">
              <p className="text-[13px] font-semibold text-brand-950">{user?.name ?? 'User'}</p>
              <p className="text-xs text-slate-400">{user?.email ?? formatDateTime(now.toISOString())}</p>
            </div>
            {can('platform:read') && (
              <button onClick={() => { navigate('/app/admin/settings'); setProfileOpen(false); }} className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-slate-700 hover:bg-slate-50">
                <Settings size={15} /> Settings
              </button>
            )}
            <div className="my-1 border-t border-slate-100" />
            <button
              onClick={() => { void logout().then(() => navigate('/login')); }}
              className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-rose-600 hover:bg-rose-50"
            >
              <LogOut size={15} /> Sign out
            </button>
          </Menu>
        </div>
      </div>

      <GlobalSearch open={searchOpen} onClose={() => setSearchOpen(false)} />
    </header>
  );
}

function Menu({ open, onClose, children, width = 'w-56' }: { open: boolean; onClose: () => void; children: React.ReactNode; width?: string }) {
  useEffect(() => {
    if (!open) return;
    function onClick() { onClose(); }
    const t = setTimeout(() => document.addEventListener('click', onClick), 0);
    return () => { clearTimeout(t); document.removeEventListener('click', onClick); };
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0, scale: 0.96, y: -4 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: -4 }}
          transition={{ duration: 0.15 }}
          onClick={(e) => e.stopPropagation()}
          className={cn('absolute right-0 z-30 mt-2 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-popover', width)}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
