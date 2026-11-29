import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Users,
  Flame,
  CalendarClock,
  Trophy,
  TrendingUp,
  Target,
  AlertCircle,
  Coins,
  ArrowRight,
  Plus,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { KpiCard } from '@/components/ui/KpiCard';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { EmptyState } from '@/components/ui/EmptyState';
import { Button } from '@/components/ui/Button';
import { formatDate, formatCurrency } from '@/lib/utils';
import { ApiError } from '@/lib/apiClient';
import { useAuth } from '@/lib/auth';
import { crmApi } from './crmApi';
import { LeadTemperatureBadge } from './components/LeadBits';
import { NewLeadModal } from './components/NewLeadModal';
import type { CRMOverviewKPIs, LeadListItem, LeadStage } from './types';

const STAGE_COLORS: Record<LeadStage, string> = {
  New: 'bg-blue-50 text-blue-700 ring-blue-600/20',
  Contacted: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  'Requirement Gathered': 'bg-purple-50 text-purple-700 ring-purple-600/20',
  'Quotation Sent': 'bg-amber-50 text-amber-700 ring-amber-600/20',
  Negotiation: 'bg-orange-50 text-orange-700 ring-orange-600/20',
  Won: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  Lost: 'bg-rose-50 text-rose-700 ring-rose-600/20',
};

export function CrmDashboardPage() {
  const { can } = useAuth();
  const [kpis, setKpis] = useState<CRMOverviewKPIs | null>(null);
  const [recentLeads, setRecentLeads] = useState<LeadListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [newLeadOpen, setNewLeadOpen] = useState(false);

  const fetchOverview = async (signal?: AbortSignal) => {
    try {
      const [overviewData, leadsData] = await Promise.all([
        crmApi.getOverview(signal),
        crmApi.listLeads({ page_size: 8 }, signal),
      ]);
      setKpis(overviewData);
      setRecentLeads(leadsData.results || []);
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      setError(err instanceof ApiError ? err.message : 'Failed to load CRM overview');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const ctrl = new AbortController();
    fetchOverview(ctrl.signal);
    return () => ctrl.abort();
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader
        title="CRM Overview"
        description="Logistics leads, sales pipeline, and follow-up activities at a glance."
        breadcrumbs={[{ label: 'CRM' }, { label: 'Overview' }]}
        actions={
          <div className="flex items-center gap-2">
            <Link to="/app/crm/pipeline">
              <Button variant="secondary" size="sm">
                View Pipeline
              </Button>
            </Link>
            <Link to="/app/crm/followups">
              <Button variant="secondary" size="sm">
                My Follow-ups
              </Button>
            </Link>
            {can('crm:write') && (
              <Button size="sm" onClick={() => setNewLeadOpen(true)}>
                <Plus size={15} className="mr-1.5" />
                New Lead
              </Button>
            )}
          </div>
        }
      />

      {error && <Card className="p-4 text-sm text-rose-700 bg-rose-50 border-rose-200">{error}</Card>}

      {/* 3.6 KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Total Leads"
          value={kpis?.total_leads ?? 0}
          icon={Users}
          index={0}
        />
        <KpiCard
          label="New (30 days)"
          value={kpis?.new_leads_30d ?? 0}
          icon={Target}
          accent="teal"
          index={1}
        />
        <KpiCard
          label="Hot Leads"
          value={kpis?.hot_leads ?? 0}
          icon={Flame}
          accent="rose"
          index={2}
        />
        <KpiCard
          label="Pending Follow-ups"
          value={kpis?.pending_followups ?? 0}
          icon={CalendarClock}
          accent="amber"
          index={3}
        />
        <KpiCard
          label="Overdue Follow-ups"
          value={kpis?.overdue_followups ?? 0}
          icon={AlertCircle}
          accent="rose"
          index={4}
        />
        <KpiCard
          label="Won (30 days)"
          value={kpis?.won_leads_30d ?? 0}
          icon={Trophy}
          accent="emerald"
          index={5}
        />
        <KpiCard
          label="Conversion %"
          value={kpis?.conversion_rate_pct ?? 0}
          format={(n) => (kpis?.conversion_rate_pct == null ? '—' : `${Number(n).toFixed(1)}%`)}
          icon={TrendingUp}
          accent="emerald"
          index={6}
        />
        <KpiCard
          label="Pipeline Value"
          value={Number(kpis?.pipeline_value_aed || 0)}
          format={(n) => formatCurrency(n)}
          icon={Coins}
          accent="brand"
          index={7}
        />
      </div>

      {/* Quick Navigation Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="p-5 flex flex-col justify-between hover:border-brand-300 transition-colors">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-semibold text-slate-900">Pipeline Board</h3>
            </div>
            <p className="text-xs text-slate-500 mb-4">
              Track freight opportunities from New to Quotation, Negotiation, and Won/Lost.
            </p>
          </div>
          <Link to="/app/crm/pipeline" className="text-xs font-medium text-brand-600 hover:text-brand-800 flex items-center gap-1">
            Open Pipeline <ArrowRight size={13} />
          </Link>
        </Card>

        <Card className="p-5 flex flex-col justify-between hover:border-brand-300 transition-colors">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-semibold text-slate-900">Leads Directory</h3>
              <span className="text-xs font-semibold px-2 py-0.5 rounded bg-blue-50 text-blue-700">{kpis?.total_leads ?? 0} Total</span>
            </div>
            <p className="text-xs text-slate-500 mb-4">
              Search and filter leads by service interest, route lanes, owner, and temperature.
            </p>
          </div>
          <Link to="/app/crm/leads" className="text-xs font-medium text-brand-600 hover:text-brand-800 flex items-center gap-1">
            View All Leads <ArrowRight size={13} />
          </Link>
        </Card>

        <Card className="p-5 flex flex-col justify-between hover:border-brand-300 transition-colors">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-semibold text-slate-900">Activities & Follow-ups</h3>
              <span className="text-xs font-semibold px-2 py-0.5 rounded bg-amber-50 text-amber-700">
                {kpis?.pending_followups ?? 0} Pending
              </span>
            </div>
            <p className="text-xs text-slate-500 mb-4">
              Manage calls, meetings, site visits, and scheduled customer check-ins.
            </p>
          </div>
          <Link to="/app/crm/followups" className="text-xs font-medium text-brand-600 hover:text-brand-800 flex items-center gap-1">
            My Follow-ups <ArrowRight size={13} />
          </Link>
        </Card>
      </div>

      {/* Recent Leads */}
      <Card>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <div>
            <h3 className="font-display text-[15px] font-semibold text-brand-950">Recent Logistics Leads</h3>
            <p className="text-xs text-slate-400">Latest transport and contract opportunities entered</p>
          </div>
          <Link to="/app/crm/leads" className="text-xs font-medium text-brand-700 hover:underline">
            View all
          </Link>
        </div>

        {loading ? (
          <div className="p-5">
            <TableSkeleton columns={6} />
          </div>
        ) : recentLeads.length === 0 ? (
          <EmptyState
            title="No leads yet"
            description="Create your first logistics lead to begin tracking potential contracts and lane requirements."
            action={
              can('crm:write') ? (
                <Button size="sm" onClick={() => setNewLeadOpen(true)}>
                  <Plus size={14} className="mr-1" />
                  Create Lead
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/60 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <th className="px-5 py-2.5 text-left">Lead No</th>
                  <th className="px-3 py-2.5 text-left">Company & Contact</th>
                  <th className="px-3 py-2.5 text-left">Industry</th>
                  <th className="px-3 py-2.5 text-left">Temperature</th>
                  <th className="px-3 py-2.5 text-left">Stage</th>
                  <th className="px-3 py-2.5 text-right">Est. Monthly Value</th>
                  <th className="px-3 py-2.5 text-left">Owner</th>
                  <th className="px-5 py-2.5 text-right">Created</th>
                </tr>
              </thead>
              <tbody>
                {recentLeads.map((lead) => (
                  <tr key={lead.id} className="border-b border-slate-100 last:border-0 hover:bg-slate-50/60">
                    <td className="px-5 py-3 font-mono text-xs font-semibold text-brand-900">
                      <Link to={`/app/crm/leads/${lead.id}`} className="hover:underline">
                        {lead.lead_no}
                      </Link>
                    </td>
                    <td className="px-3 py-3">
                      <Link to={`/app/crm/leads/${lead.id}`} className="font-medium text-slate-900 hover:underline">
                        {lead.company_name}
                      </Link>
                      <p className="text-xs text-slate-500">{lead.contact_person}</p>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-600">{lead.industry}</td>
                    <td className="px-3 py-3">
                      <LeadTemperatureBadge temperature={lead.temperature} />
                    </td>
                    <td className="px-3 py-3">
                      <span
                        className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${
                          STAGE_COLORS[lead.stage] || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {lead.stage}
                      </span>
                    </td>
                    <td className="px-3 py-3 text-right font-medium text-slate-900 text-xs">
                      {lead.est_monthly_value ? formatCurrency(Number(lead.est_monthly_value)) : '—'}
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-600">{lead.owner_name || '—'}</td>
                    <td className="px-5 py-3 text-right text-xs text-slate-500">{formatDate(lead.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {newLeadOpen && (
        <NewLeadModal
          open={newLeadOpen}
          onClose={() => setNewLeadOpen(false)}
          onCreated={() => fetchOverview()}
        />
      )}
    </div>
  );
}
