import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Plus, Building2, Phone, Mail, ArrowUpRight, Users, Flame, Coins, AlertCircle } from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { KpiCard } from '@/components/ui/KpiCard';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { EmptyState } from '@/components/ui/EmptyState';
import { formatDate, formatCurrency } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import { useAuth } from '@/lib/auth';
import { crmApi, type LeadFilterQuery } from './crmApi';
import { NewLeadModal } from './components/NewLeadModal';
import {
  LEAD_STAGES,
  LEAD_TEMPERATURES,
  LEAD_SOURCES,
  type LeadListItem,
} from './types';

export function LeadsPage() {
  const { can } = useAuth();
  const { currencyCode } = getAppSettings();
  const [params, setParams] = useSearchParams();
  const [leads, setLeads] = useState<LeadListItem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [summary, setSummary] = useState<{
    total_leads: number;
    hot_leads: number;
    open_pipeline_value: string;
    overdue_followups: number;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(params.get('new') === 'true');

  const stage = params.get('stage') || '';
  const temperature = params.get('temperature') || '';
  const source = params.get('source') || '';
  const search = params.get('q') || '';
  const page = parseInt(params.get('page') || '1', 10);

  const loadLeads = useCallback(() => {
    setLoading(true);
    const query: LeadFilterQuery = {
      page,
      search: search || undefined,
      stage: stage || undefined,
      temperature: temperature || undefined,
      source: source || undefined,
    };

    crmApi
      .listLeads(query)
      .then((res) => {
        setLeads(res.results || []);
        setTotalCount(res.count || 0);
        setSummary(res.summary || null);
        setError(null);
      })
      .catch((err: Error) => {
        setError(err.message || 'Failed to load commercial leads.');
      })
      .finally(() => setLoading(false));
  }, [stage, temperature, source, search, page]);

  useEffect(() => {
    loadLeads();
  }, [loadLeads]);

  const updateParam = (key: string, value: string) => {
    setParams((prev) => {
      const p = new URLSearchParams(prev);
      if (value) p.set(key, value);
      else p.delete(key);
      p.set('page', '1');
      return p;
    });
  };

  const getTemperatureBadge = (temp: string) => {
    switch (temp) {
      case 'Hot':
        return 'bg-rose-50 text-rose-700 border-rose-200';
      case 'Warm':
        return 'bg-amber-50 text-amber-700 border-amber-200';
      case 'Cold':
      default:
        return 'bg-sky-50 text-sky-700 border-sky-200';
    }
  };

  const getStageBadge = (st: string) => {
    switch (st) {
      case 'Won':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200';
      case 'Lost':
        return 'bg-slate-100 text-slate-600 border-slate-200';
      case 'Negotiation':
        return 'bg-purple-50 text-purple-700 border-purple-200';
      case 'Quotation Sent':
        return 'bg-indigo-50 text-indigo-700 border-indigo-200';
      default:
        return 'bg-blue-50 text-blue-700 border-blue-200';
    }
  };

  return (
    <div>
      <PageHeader
        title="Commercial Leads"
        description={`Prospective freight clients, lane requirements, and conversion pipeline (${totalCount} total).`}
        breadcrumbs={[{ label: 'CRM' }, { label: 'Leads' }]}
        actions={
          can('crm:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
              New Lead
            </Button>
          ) : undefined
        }
      />

      {/* KPI Summary Cards (CRM-4) */}
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Total Leads"
          value={summary?.total_leads ?? totalCount}
          icon={Users}
          accent="brand"
          index={0}
        />
        <KpiCard
          label="Hot Leads"
          value={summary?.hot_leads ?? 0}
          icon={Flame}
          accent="rose"
          index={1}
        />
        <KpiCard
          label={`Open Pipeline Value (${currencyCode})`}
          value={Number(summary?.open_pipeline_value || 0)}
          format={(n) => formatCurrency(n)}
          icon={Coins}
          accent="teal"
          index={2}
        />
        <KpiCard
          label="Overdue Follow-ups"
          value={summary?.overdue_followups ?? 0}
          icon={AlertCircle}
          accent="rose"
          index={3}
        />
      </div>

      <Card className="mb-6">
        <Toolbar>
          <SearchInput
            value={search}
            onChange={(val) => updateParam('q', val)}
            placeholder="Search company, contact, lead number, email..."
            className="w-full sm:w-72"
          />

          <div className="flex flex-wrap items-center gap-2">
            <Select
              value={stage}
              onChange={(e) => updateParam('stage', e.target.value)}
              options={[{ label: 'All Stages', value: '' }, ...LEAD_STAGES.map((s) => ({ label: s, value: s }))]}
              className="w-40 text-xs"
            />

            <Select
              value={temperature}
              onChange={(e) => updateParam('temperature', e.target.value)}
              options={[{ label: 'All Temperatures', value: '' }, ...LEAD_TEMPERATURES.map((t) => ({ label: t, value: t }))]}
              className="w-36 text-xs"
            />

            <Select
              value={source}
              onChange={(e) => updateParam('source', e.target.value)}
              options={[{ label: 'All Sources', value: '' }, ...LEAD_SOURCES.map((s) => ({ label: s, value: s }))]}
              className="w-36 text-xs"
            />
          </div>
        </Toolbar>

        {loading ? (
          <TableSkeleton rows={6} columns={6} />
        ) : error ? (
          <div className="p-8 text-center text-rose-600 text-sm">{error}</div>
        ) : leads.length === 0 ? (
          <EmptyState
            icon={Building2}
            title="No commercial leads found"
            description="No leads match the selected stage, temperature, or search criteria."
            action={
              can('crm:write') ? (
                <Button variant="outline" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
                  Create Lead
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50/75 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Lead Ref</th>
                  <th className="px-4 py-3">Company & Contact</th>
                  <th className="px-4 py-3">Industry</th>
                  <th className="px-4 py-3">Temperature</th>
                  <th className="px-4 py-3">Stage</th>
                  <th className="px-4 py-3 text-right">Est. Monthly Value</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {leads.map((lead) => (
                  <tr key={lead.id} className="transition-colors hover:bg-slate-50/80">
                    <td className="px-4 py-3.5 font-medium text-brand-900">
                      <Link to={`/app/crm/leads/${lead.id}`} className="hover:underline flex items-center gap-1 font-semibold text-brand-700">
                        {lead.lead_no}
                      </Link>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="font-semibold text-slate-900">{lead.company_name}</div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-slate-500">
                        <span>{lead.contact_person}</span>
                        {lead.phone && (
                          <span className="flex items-center gap-0.5 text-[11px] text-slate-400">
                            <Phone size={10} /> {lead.phone}
                          </span>
                        )}
                        {lead.email && (
                          <span className="flex items-center gap-0.5 text-[11px] text-slate-400">
                            <Mail size={10} /> {lead.email}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-slate-600">{lead.industry}</td>
                    <td className="px-4 py-3.5">
                      <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${getTemperatureBadge(lead.temperature)}`}>
                        {lead.temperature}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold ${getStageBadge(lead.stage)}`}>
                        {lead.stage}
                      </span>
                      {lead.customer_name && (
                        <div className="mt-1 text-[10.5px] text-emerald-700 font-medium">
                          Linked: {lead.customer_name}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-right font-medium text-slate-900">
                      {lead.est_monthly_value ? formatCurrency(parseFloat(lead.est_monthly_value)) : '—'}
                      {lead.est_monthly_trips ? (
                        <div className="text-[10.5px] text-slate-400">{lead.est_monthly_trips} trips/mo</div>
                      ) : null}
                    </td>
                    <td className="px-4 py-3.5 text-slate-600">{lead.owner_name || 'Unassigned'}</td>
                    <td className="px-4 py-3.5 text-slate-500">{formatDate(lead.created_at)}</td>
                    <td className="px-4 py-3.5 text-right">
                      <Link
                        to={`/app/crm/leads/${lead.id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        View <ArrowUpRight size={12} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <NewLeadModal
        open={showNew}
        onClose={() => setShowNew(false)}
        onCreated={loadLeads}
      />
    </div>
  );
}
