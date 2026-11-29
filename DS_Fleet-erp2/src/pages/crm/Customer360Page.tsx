import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { Phone, Mail, FileText } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { StatusBadge } from '@/components/ui/Badge';
import { EmptyState } from '@/components/ui/EmptyState';
import { PageHeader } from '@/components/layout/PageHeader';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { formatCurrency, formatDate } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import { crmApi } from './crmApi';
import type { Customer360Data } from './types';

function formatEnum(val: string | null | undefined): string {
  if (!val) return '—';
  return val
    .replace(/_/g, ' ')
    .split(' ')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(' ');
}

export function Customer360View({ customerId }: { customerId?: string }) {
  const params = useParams();
  const id = customerId || params.id;
  const { can } = useAuth();

  const [data, setData] = useState<Customer360Data | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    const ctrl = new AbortController();
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await crmApi.getCustomer360(id, ctrl.signal);
        setData(res);
      } catch (err: any) {
        if (err.name === 'AbortError') return;
        setError(err?.message || 'Failed to load Customer 360 data.');
      } finally {
        setLoading(false);
      }
    })();
    return () => ctrl.abort();
  }, [id]);

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        <TableSkeleton columns={4} />
        <TableSkeleton columns={3} />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="p-6">
        <Card className="p-6 text-center text-sm text-rose-600 bg-rose-50 border-rose-200">
          {error || 'Customer 360 data unavailable.'}
        </Card>
      </div>
    );
  }

  const {
    header,
    contacts,
    contracts,
    recent_rrrs,
    recent_jobs,
    recent_trips,
    recent_invoices,
    ar_aging,
    linked_leads,
    linked_activities,
  } = data;

  const canSeeFinance = header.can_view_finance && (can('billing:read') || can('finance:read'));
  const canSeeOps = can('jobs:read') || can('trips:read');
  const canSeeCrm = can('crm:read');

  return (
    <div className="space-y-6 p-1">
      <PageHeader
        title={`${header.name} (360° View)`}
        description={`Comprehensive operational, commercial, and financial intelligence for ${header.name}.`}
        breadcrumbs={[
          { label: 'Customers', to: '/app/customers' },
          { label: header.name, to: `/app/customers/${id}` },
          { label: 'Customer 360' },
        ]}
      />
      {/* 1. Header Information */}
      <Card className="p-5 border-l-4 border-l-brand-600">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded bg-brand-50 text-brand-700">
                {header.code}
              </span>
              <h2 className="text-xl font-bold text-slate-900">{header.name}</h2>
              <StatusBadge status={header.status} />
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-xs text-slate-500">
              {Boolean(header.ntn || header.strn || header.tax_registration_no || header.cnic) && (
                <div className="inline-flex flex-wrap items-center gap-x-2 gap-y-0.5">
                  {[
                    header.ntn && `NTN: ${header.ntn}`,
                    (header.strn || header.tax_registration_no) && `STRN: ${header.strn || header.tax_registration_no}`,
                    header.cnic && `CNIC: ${header.cnic}`,
                  ]
                    .filter(Boolean)
                    .map((item, idx) => (
                      <span key={idx} className="inline-flex items-center whitespace-nowrap">
                        {idx > 0 && <span className="text-slate-400 mr-2 select-none">·</span>}
                        <strong className="font-mono text-slate-700">{item}</strong>
                      </span>
                    ))}
                </div>
              )}
              {header.branch_name && <span>Branch: {header.branch_name}</span>}
              <span>Terms: {header.payment_terms_days ? `${header.payment_terms_days} Days` : 'Cash'}</span>
              <span>Billing Cycle: {formatEnum(header.billing_cycle || 'monthly')}</span>
            </div>
          </div>

          {/* Credit & Exposure Bar (if authorized) */}
          {canSeeFinance && (
            <div className="flex items-center gap-4 border-t md:border-t-0 md:border-l border-slate-200 pt-3 md:pt-0 md:pl-5">
              <div>
                <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wide">Credit Limit</p>
                <p className="font-semibold text-slate-900 text-sm">
                  {header.credit_limit ? formatCurrency(Number(header.credit_limit)) : 'Unlimited'}
                </p>
              </div>
              <div>
                <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wide">Outstanding AR</p>
                <p className="font-semibold text-amber-800 text-sm">
                  {formatCurrency(Number(header.outstanding_ar || 0))}
                </p>
              </div>
              <div>
                <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wide">Available Credit</p>
                <p
                  className={`font-semibold text-sm ${
                    header.available_credit && Number(header.available_credit) < 0
                      ? 'text-rose-600'
                      : 'text-emerald-700'
                  }`}
                >
                  {header.available_credit ? formatCurrency(Number(header.available_credit)) : 'Unlimited'}
                </p>
              </div>
            </div>
          )}
        </div>
      </Card>

      {/* 2. Commercial Contracts & Active Tariffs */}
      <Card>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <FileText size={16} className="text-brand-600" />
            <h3 className="font-semibold text-slate-900 text-sm">Commercial Contracts & Rate Cards</h3>
          </div>
          <span className="text-xs text-slate-500">{contracts.length} Contract(s)</span>
        </div>
        <div className="p-4">
          {contracts.length === 0 ? (
            <EmptyState title="No commercial contracts" description="No active or past commercial agreements registered for this customer." />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {contracts.map((ct) => (
                <div key={ct.id} className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/50">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-semibold text-brand-900">{ct.contract_code}</span>
                    <StatusBadge status={ct.status} />
                  </div>
                  <h4 className="font-medium text-slate-900 text-sm mt-1">{ct.title}</h4>
                  <p className="text-xs text-slate-500 mt-0.5">Type: {formatEnum(ct.contract_type)}</p>
                  {ct.active_rate_card ? (
                    <div className="mt-2 pt-2 border-t border-slate-200 text-xs text-emerald-800 flex items-center justify-between">
                      <span>Tariff: <strong className="font-medium text-slate-800">{ct.active_rate_card.label || ct.active_rate_card.tariff_display || ct.active_rate_card.code}</strong></span>
                      <span className="font-medium px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[11px]">Active</span>
                    </div>
                  ) : (
                    <p className="mt-2 text-xs text-amber-700">No active tariff linked</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </Card>

      {/* 3. Operations: Recent RRRs, Jobs & Trips */}
      {canSeeOps && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* RRRs */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <span className="text-xs font-semibold text-slate-900">Recent RRRs</span>
              <span className="text-[11px] text-slate-400">{recent_rrrs.length}</span>
            </div>
            <div className="p-3 divide-y divide-slate-100">
              {recent_rrrs.length === 0 ? (
                <EmptyState title="No RRRs found" description="No rate requests logged for this customer." />
              ) : (
                recent_rrrs.map((r) => (
                  <div key={r.id} className="py-2 flex items-center justify-between text-xs">
                    <div>
                      <span className="font-mono font-medium text-brand-900">{r.rrr_number}</span>
                      <p className="text-[11px] text-slate-400">{formatDate(r.created_at)}</p>
                    </div>
                    <StatusBadge status={r.status} />
                  </div>
                ))
              )}
            </div>
          </Card>

          {/* Jobs */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <span className="text-xs font-semibold text-slate-900">Recent Jobs</span>
              <span className="text-[11px] text-slate-400">{recent_jobs.length}</span>
            </div>
            <div className="p-3 divide-y divide-slate-100">
              {recent_jobs.length === 0 ? (
                <EmptyState title="No freight jobs found" description="No operational cargo jobs logged for this customer." />
              ) : (
                recent_jobs.map((j) => (
                  <div key={j.id} className="py-2 flex items-center justify-between text-xs">
                    <div>
                      <span className="font-mono font-medium text-brand-900">{j.job_number}</span>
                      <p className="text-[11px] text-slate-400">{formatDate(j.created_at)}</p>
                    </div>
                    <StatusBadge status={j.status} />
                  </div>
                ))
              )}
            </div>
          </Card>

          {/* Trips */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <span className="text-xs font-semibold text-slate-900">Recent Trips</span>
              <span className="text-[11px] text-slate-400">{recent_trips.length}</span>
            </div>
            <div className="p-3 divide-y divide-slate-100">
              {recent_trips.length === 0 ? (
                <EmptyState title="No dispatch trips found" description="No hauling trips recorded for this customer." />
              ) : (
                recent_trips.map((t) => (
                  <div key={t.id} className="py-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-medium text-brand-900">{t.trip_number}</span>
                      <StatusBadge status={t.status} />
                    </div>
                    <p className="text-[11px] text-slate-500 truncate mt-0.5">{t.origin} → {t.destination}</p>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      )}

      {/* 4. Financials & AR Aging (Permission scoped) */}
      {canSeeFinance && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Recent Invoices */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
              <h3 className="font-semibold text-slate-900 text-sm">Recent Invoices</h3>
              <span className="text-xs text-slate-500">{recent_invoices.length}</span>
            </div>
            <div className="p-4 divide-y divide-slate-100">
              {recent_invoices.length === 0 ? (
                <EmptyState title="No invoices issued" description="No billing tax invoices generated for this customer." />
              ) : (
                recent_invoices.map((inv) => (
                  <div key={inv.id} className="py-2.5 flex items-center justify-between text-xs">
                    <div>
                      <span className="font-mono font-medium text-brand-900">{inv.invoice_number}</span>
                      <p className="text-[11px] text-slate-400">
                        {formatDate(inv.created_at)} · Due: {inv.due_date ? formatDate(inv.due_date) : '—'}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-slate-900">{formatCurrency(Number(inv.total_amount))}</p>
                      <StatusBadge status={inv.status} />
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>

          {/* AR Aging */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
              <h3 className="font-semibold text-slate-900 text-sm">AR Aging Analysis</h3>
              <span className="text-xs font-mono font-semibold text-amber-800">
                Total: {formatCurrency(Number(ar_aging?.total || 0))}
              </span>
            </div>
            <div className="p-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
                <div className="p-2.5 rounded bg-slate-50 border border-slate-100">
                  <p className="text-[10px] text-slate-500 uppercase font-semibold">Current</p>
                  <p className="font-medium text-slate-800 text-xs mt-1">
                    {formatCurrency(Number(ar_aging?.current || 0))}
                  </p>
                </div>
                <div className="p-2.5 rounded bg-amber-50/50 border border-amber-100">
                  <p className="text-[10px] text-amber-700 uppercase font-semibold">1-30 Days</p>
                  <p className="font-medium text-amber-800 text-xs mt-1">
                    {formatCurrency(Number(ar_aging?.bucket_1_30 || 0))}
                  </p>
                </div>
                <div className="p-2.5 rounded bg-orange-50/50 border border-orange-100">
                  <p className="text-[10px] text-orange-700 uppercase font-semibold">31-60 Days</p>
                  <p className="font-medium text-orange-800 text-xs mt-1">
                    {formatCurrency(Number(ar_aging?.bucket_31_60 || 0))}
                  </p>
                </div>
                <div className="p-2.5 rounded bg-rose-50/50 border border-rose-100">
                  <p className="text-[10px] text-rose-700 uppercase font-semibold">61+ Days</p>
                  <p className="font-medium text-rose-800 text-xs mt-1">
                    {formatCurrency(Number(ar_aging?.bucket_61_90 || 0) + Number(ar_aging?.bucket_91_plus || 0))}
                  </p>
                </div>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* 5. Key Contacts */}
      <Card>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h3 className="font-semibold text-slate-900 text-sm">Key Contacts</h3>
          <span className="text-xs text-slate-500">{contacts.length} Contact(s)</span>
        </div>
        <div className="p-4">
          {contacts.length === 0 ? (
            <EmptyState title="No key contacts" description="No authorized representatives or billing contacts logged." />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
              {contacts.map((ct) => (
                <div key={ct.id} className="p-3 rounded-lg border border-slate-200 bg-white">
                  <h4 className="font-semibold text-slate-900 text-xs">{ct.name}</h4>
                  <p className="text-[11px] text-brand-700 font-medium">{ct.contact_role || 'Contact'}</p>
                  <div className="mt-2 space-y-1 text-xs text-slate-500">
                    {ct.phone && (
                      <p className="flex items-center gap-1.5 truncate">
                        <Phone size={12} className="text-slate-400 shrink-0" /> {ct.phone}
                      </p>
                    )}
                    {ct.email && (
                      <p className="flex items-center gap-1.5 truncate">
                        <Mail size={12} className="text-slate-400 shrink-0" /> {ct.email}
                      </p>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Card>

      {/* 6. Linked CRM Leads & Activities */}
      {canSeeCrm && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Linked CRM Leads */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
              <h3 className="font-semibold text-slate-900 text-sm">Linked CRM Leads</h3>
              <span className="text-xs text-slate-500">{linked_leads.length}</span>
            </div>
            <div className="p-4 divide-y divide-slate-100">
              {linked_leads.length === 0 ? (
                <EmptyState title="No linked leads" description="No CRM sales leads converted or linked to this account." />
              ) : (
                linked_leads.map((l) => (
                  <div key={l.id} className="py-2.5 flex items-center justify-between text-xs">
                    <div>
                      <Link to={`/app/crm/leads/${l.id}`} className="font-mono font-medium text-brand-900 hover:underline">
                        {l.lead_no}
                      </Link>
                      <p className="text-slate-700 font-medium">{l.company_name}</p>
                      {l.est_monthly_value && (
                        <p className="text-[11px] text-slate-400">
                          Est. Value: {formatCurrency(Number(l.est_monthly_value))}
                        </p>
                      )}
                    </div>
                    <div className="text-right">
                      <StatusBadge status={l.stage} />
                      {l.converted_at && (
                        <p className="text-[10px] text-slate-400 mt-1">
                          Converted: {formatDate(l.converted_at)}
                        </p>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>

          {/* Linked CRM Activities & Follow-ups */}
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
              <h3 className="font-semibold text-slate-900 text-sm">Follow-up Activities & Engagement</h3>
              <span className="text-xs text-slate-500">{linked_activities.length}</span>
            </div>
            <div className="p-4 divide-y divide-slate-100">
              {linked_activities.length === 0 ? (
                <EmptyState title="No activities logged" description="No customer relationship follow-ups logged." />
              ) : (
                linked_activities.map((a, idx) => (
                  <div key={idx} className="py-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <span className="font-medium px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px]">
                          {a.activity_type}
                        </span>
                        <span className="font-medium text-slate-900">{a.subject}</span>
                      </div>
                      <StatusBadge status={a.status} />
                    </div>
                    {a.due_at && <p className="text-[11px] text-slate-400 mt-0.5">Due: {formatDate(a.due_at)}</p>}
                    {a.notes && <p className="text-slate-600 text-xs mt-1 italic">"{a.notes}"</p>}
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
