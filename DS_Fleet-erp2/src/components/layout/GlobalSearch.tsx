import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Search,
  X,
  ClipboardList,
  Briefcase,
  Route,
  Truck,
  UserRound,
  FileText,
  Wrench,
  PackageSearch,
  Building2,
  Loader2,
} from 'lucide-react';
import { createPortal } from 'react-dom';
import { useAuth } from '@/lib/auth';
import { opsApi } from '@/lib/opsApi';
import { masterdataApi } from '@/lib/masterdataApi';
import { billingApi } from '@/lib/billingApi';
import { maintenanceApi } from '@/lib/maintenanceApi';

function toList<T>(res: any): T[] {
  if (!res) return [];
  if (Array.isArray(res)) return res;
  return res.results || [];
}

interface SearchResult {
  id: string;
  title: string;
  subtitle: string;
  group: string;
  icon: typeof Search;
  to: string;
}

/**
 * Universal search across the live database:
 * Vehicles, Drivers, Customers, Invoices, Maintenance Jobs, Trips, Operational Jobs, and RRRs.
 */
export function GlobalSearch({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { can } = useAuth();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    if (!open) setQuery('');
  }, [open]);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults([]);
      return;
    }
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      setLoading(true);
      const tasks: Promise<SearchResult[]>[] = [];

      if (can('rrr:read')) {
        tasks.push(
          opsApi.rrrs
            .list({ search: q, page_size: 6 }, ctrl.signal)
            .then((r) =>
              toList<any>(r).map((x: any) => ({
                id: x.id,
                title: x.rrr_no || 'RRR',
                subtitle: `${x.customer_name || x.company_code || ''} — ${x.status}`,
                group: 'RRR',
                icon: ClipboardList,
                to: `/app/rrr/${x.id}`,
              }))
            )
            .catch(() => [])
        );
      }

      if (can('jobs:read')) {
        tasks.push(
          opsApi.jobs
            .list({ search: q, page_size: 6 }, ctrl.signal)
            .then((r) =>
              toList<any>(r).map((x: any) => ({
                id: x.id,
                title: x.job_no,
                subtitle: `${x.customer_name || ''} — ${x.status}`,
                group: 'Jobs',
                icon: Briefcase,
                to: '/app/jobs',
              }))
            )
            .catch(() => [])
        );
      }

      if (can('trips:read')) {
        tasks.push(
          opsApi.trips
            .list({ search: q, page_size: 6 }, ctrl.signal)
            .then((r) =>
              toList<any>(r).map((x: any) => ({
                id: x.id,
                title: x.trip_no,
                subtitle: `${x.vehicle_unit_no ? `Unit ${x.vehicle_unit_no}` : ''} — ${x.status}`,
                group: 'Trips',
                icon: Route,
                to: `/app/trips/${x.id}`,
              }))
            )
            .catch(() => [])
        );
      }

      if (can('fleet:read') || can('drivers:read')) {
        tasks.push(
          masterdataApi.vehicles
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((v: any) => ({
                id: v.id,
                title: `${v.unit_no} — ${v.registration_no}`,
                subtitle: `${v.vehicle_type_code || ''} — ${v.current_status}`,
                group: 'Vehicles',
                icon: Truck,
                to: `/app/fleet/vehicles/${v.id}`,
              }))
            )
            .catch(() => [])
        );

        tasks.push(
          masterdataApi.drivers
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((d: any) => ({
                id: d.id,
                title: d.full_name,
                subtitle: `${[d.employee_code, d.cnic, d.phone].filter(Boolean).join(' • ')} — ${d.status}`,
                group: 'Drivers',
                icon: UserRound,
                to: `/app/fleet/drivers/${d.id}`,
              }))
            )
            .catch(() => [])
        );
      }

      if (can('customers:read')) {
        tasks.push(
          masterdataApi.customers
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((c: any) => ({
                id: c.id,
                title: c.name,
                subtitle: `${c.customer_code} — ${c.status}`,
                group: 'Customers',
                icon: Building2,
                to: `/app/customers/${c.id}`,
              }))
            )
            .catch(() => [])
        );
      }

      if (can('billing:read')) {
        tasks.push(
          billingApi.invoices
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((i: any) => ({
                id: i.id,
                title: i.invoice_no,
                subtitle: `${i.customer_name || 'Customer'} — ${i.status}`,
                group: 'Invoices',
                icon: FileText,
                to: `/app/finance/invoices/${i.id}`,
              }))
            )
            .catch(() => [])
        );
      }

      if (can('maintenance:read')) {
        tasks.push(
          maintenanceApi.jobs
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((m: any) => ({
                id: m.id,
                title: m.job_card_no,
                subtitle: `${m.maintenance_type} — ${m.status}`,
                group: 'Maintenance',
                icon: Wrench,
                to: '/app/maintenance',
              }))
            )
            .catch(() => [])
        );

        tasks.push(
          maintenanceApi.workshops
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((w: any) => ({
                id: w.id,
                title: w.name,
                subtitle: `Workshop ${w.code || ''} — ${w.workshop_type || ''}`,
                group: 'Workshops',
                icon: Building2,
                to: '/app/maintenance/workshops',
              }))
            )
            .catch(() => [])
        );

        tasks.push(
          maintenanceApi.parts
            .list({ search: q, page_size: 6 })
            .then((r) =>
              toList<any>(r).map((p: any) => ({
                id: p.id,
                title: p.name,
                subtitle: `Part #${p.part_number} — ${p.stock_quantity ?? 0} in stock`,
                group: 'Parts',
                icon: PackageSearch,
                to: '/app/maintenance/parts',
              }))
            )
            .catch(() => [])
        );
      }

      const qLower = q.toLowerCase();
      Promise.all(tasks)
        .then((groups) => {
          const flat = groups.flat();
          // Verify partial match case-insensitively so unrelated records are never shown
          const filtered = flat.filter(
            (item) =>
              item.title.toLowerCase().includes(qLower) ||
              item.subtitle.toLowerCase().includes(qLower)
          );
          setResults(filtered);
        })
        .finally(() => setLoading(false));
    }, 250);

    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [query, can]);

  const grouped = useMemo(() => {
    const map = new Map<string, SearchResult[]>();
    for (const r of results) {
      if (!map.has(r.group)) map.set(r.group, []);
      map.get(r.group)!.push(r);
    }
    return Array.from(map.entries());
  }, [results]);

  function go(to: string) {
    navigate(to);
    onClose();
  }

  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[60] flex items-start justify-center pt-[12vh]">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="absolute inset-0 bg-brand-950/40 backdrop-blur-[2px]"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.97, y: -8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: -8 }}
            transition={{ duration: 0.15 }}
            className="relative w-full max-w-2xl overflow-hidden rounded-xl bg-white shadow-2xl ring-1 ring-slate-900/10"
          >
            <div className="flex items-center border-b border-slate-100 px-4 py-3">
              <Search size={18} className="text-slate-400" />
              <input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search vehicles, drivers, customers, trips, jobs, invoices, parts..."
                className="ml-3 flex-1 bg-transparent text-[14px] text-slate-800 placeholder-slate-400 outline-none"
              />
              {loading && <Loader2 size={16} className="animate-spin text-slate-400 mr-2" />}
              {query && (
                <button onClick={() => setQuery('')} className="p-1 text-slate-400 hover:text-slate-600">
                  <X size={15} />
                </button>
              )}
            </div>

            <div className="max-h-[60vh] overflow-y-auto p-2">
              {query.trim() && results.length === 0 && !loading && (
                <p className="py-8 text-center text-xs text-slate-400">
                  No matching entities found for &ldquo;{query}&rdquo;
                </p>
              )}

              {grouped.map(([groupName, items]) => (
                <div key={groupName} className="mb-3 last:mb-0">
                  <p className="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    {groupName}
                  </p>
                  <div className="space-y-0.5">
                    {items.map((r) => (
                      <button
                        key={`${r.group}-${r.id}`}
                        onClick={() => go(r.to)}
                        className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors hover:bg-slate-50"
                      >
                        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-600">
                          <r.icon size={15} />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-semibold text-brand-950">{r.title}</p>
                          <p className="truncate text-[11px] text-slate-500">{r.subtitle}</p>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              ))}

              {!query.trim() && (
                <div className="px-4 py-8 text-center text-xs text-slate-400">
                  Type to search across Vehicles, Drivers, Customers, Trips, Jobs, Invoices, and Inventory.
                </div>
              )}
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body
  );
}
