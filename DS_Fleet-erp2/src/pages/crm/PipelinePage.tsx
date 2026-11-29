import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  Plus,
  ArrowRight,
  RotateCcw,
  User,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { Field, Select, Input, Textarea } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { formatCurrency } from '@/lib/format';
import { useAuth } from '@/lib/auth';
import { ApiError } from '@/lib/apiClient';
import { crmApi } from './crmApi';
import { NewLeadModal } from './components/NewLeadModal';
import {
  LEAD_STAGES,
  LOST_REASONS,
  type LeadStage,
  type LeadListItem,
  type PipelineStageSummary,
} from './types';

export function PipelinePage() {
  const toast = useToast();
  const { can } = useAuth();
  const [pipeline, setPipeline] = useState<Record<string, PipelineStageSummary>>({});
  const [loading, setLoading] = useState(true);
  const [showNew, setShowNew] = useState(false);

  // Stage transition modal
  const [movingLead, setMovingLead] = useState<LeadListItem | null>(null);
  const [destStage, setDestStage] = useState<LeadStage>('Contacted');
  const [lostReason, setLostReason] = useState('Price too high');
  const [lostDetails, setLostDetails] = useState('');
  const [notes, setNotes] = useState('');
  const [savingMove, setSavingMove] = useState(false);

  const loadPipeline = useCallback(() => {
    setLoading(true);
    crmApi
      .getPipeline()
      .then((res) => {
        setPipeline(res || {});
      })
      .catch((err) => {
        toast({
          type: 'error',
          title: 'Could not load pipeline',
          description: err instanceof Error ? err.message : undefined,
        });
      })
      .finally(() => setLoading(false));
  }, [toast]);

  useEffect(() => {
    loadPipeline();
  }, [loadPipeline]);

  const handlePromptMove = (lead: LeadListItem, target: LeadStage) => {
    setMovingLead(lead);
    setDestStage(target);
    setLostReason('Price too high');
    setLostDetails('');
    setNotes('');
  };

  const handleConfirmMove = async () => {
    if (!movingLead) return;
    setSavingMove(true);
    try {
      const payload: {
        stage: LeadStage;
        lost_reason?: string;
        lost_reason_details?: string;
        notes?: string;
      } = {
        stage: destStage,
        notes: notes.trim() || undefined,
      };

      if (destStage === 'Lost') {
        payload.lost_reason = lostReason;
        payload.lost_reason_details = lostDetails.trim();
      }

      await crmApi.changeStage(movingLead.id, payload);
      toast({ type: 'success', title: `Moved to ${destStage}` });
      setMovingLead(null);
      loadPipeline();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not move lead stage',
        description: err instanceof ApiError ? err.message : 'An error occurred.',
      });
    } finally {
      setSavingMove(false);
    }
  };

  const getTemperatureClass = (temp: string) => {
    switch (temp) {
      case 'Hot':
        return 'border-rose-400 bg-rose-50 text-rose-800';
      case 'Warm':
        return 'border-amber-400 bg-amber-50 text-amber-800';
      default:
        return 'border-sky-300 bg-sky-50 text-sky-800';
    }
  };

  return (
    <div>
      <PageHeader
        title="Sales Pipeline"
        description="Track and advance prospective accounts through qualification, quote, negotiation, and closure."
        breadcrumbs={[{ label: 'CRM' }, { label: 'Pipeline' }]}
        actions={
          can('crm:write') ? (
            <Button variant="primary" size="sm" icon={Plus} onClick={() => setShowNew(true)}>
              New Lead
            </Button>
          ) : undefined
        }
      />

      {loading ? (
        <div className="flex gap-4 overflow-x-auto pb-4">
          {LEAD_STAGES.map((s) => (
            <div key={s} className="w-80 shrink-0 h-96 rounded-xl border border-slate-200 bg-slate-50/60 animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="flex gap-4 overflow-x-auto pb-6">
          {LEAD_STAGES.map((st) => {
            const summary = pipeline[st] || { stage: st, count: 0, total_value: 0, leads: [] };
            const isWon = st === 'Won';
            const isLost = st === 'Lost';

            return (
              <div
                key={st}
                className="w-80 shrink-0 flex flex-col rounded-xl border border-slate-200 bg-slate-50/80 shadow-xs"
              >
                {/* Column Header */}
                <div className="border-b border-slate-200/80 p-3.5 bg-white rounded-t-xl">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-800">
                      {st}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">
                      {summary.count}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500 font-medium">
                    <span>Est. Monthly:</span>
                    <span className="font-bold text-brand-900">
                      {formatCurrency(summary.total_value)}
                    </span>
                  </div>
                </div>

                {/* Cards Container */}
                <div className="p-3 space-y-3 flex-1 overflow-y-auto max-h-[calc(100vh-250px)]">
                  {summary.leads.length === 0 ? (
                    <div className="p-6 text-center text-xs text-slate-400">
                      No leads in this stage
                    </div>
                  ) : (
                    summary.leads.map((lead) => (
                      <Card
                        key={lead.id}
                        className="p-3.5 shadow-xs transition-shadow hover:shadow-card bg-white border-slate-200"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <Link
                            to={`/app/crm/leads/${lead.id}`}
                            className="font-bold text-xs text-brand-950 hover:underline hover:text-brand-700"
                          >
                            {lead.company_name}
                          </Link>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold border ${getTemperatureClass(
                              lead.temperature
                            )}`}
                          >
                            {lead.temperature}
                          </span>
                        </div>

                        <div className="mt-1 text-[11px] text-slate-500">
                          <span>{lead.lead_no}</span> · <span>{lead.contact_person}</span>
                        </div>

                        <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-500">
                          <User size={11} className="text-slate-400" />
                          <span>Owner: {lead.owner_name || 'Unassigned'}</span>
                        </div>

                        <div className="mt-2.5 flex items-center justify-between border-t border-slate-100 pt-2 text-[11px]">
                          <span className="text-slate-400">{lead.industry}</span>
                          <span className="font-bold text-slate-900">
                            {lead.est_monthly_value
                              ? formatCurrency(parseFloat(lead.est_monthly_value))
                              : '—'}
                          </span>
                        </div>

                        {/* Stage Action Triggers */}
                        {can('crm:write') && !isWon && (
                          <div className="mt-3 flex items-center justify-between gap-1 border-t border-slate-100 pt-2">
                            {/* Quick Next Stage */}
                            {st === 'New' && (
                              <button
                                type="button"
                                onClick={() => handlePromptMove(lead, 'Contacted')}
                                className="text-[11px] font-medium text-brand-700 hover:underline flex items-center gap-0.5"
                              >
                                Contacted <ArrowRight size={10} />
                              </button>
                            )}
                            {st === 'Contacted' && (
                              <button
                                type="button"
                                onClick={() => handlePromptMove(lead, 'Requirement Gathered')}
                                className="text-[11px] font-medium text-brand-700 hover:underline flex items-center gap-0.5"
                              >
                                Gathered <ArrowRight size={10} />
                              </button>
                            )}
                            {st === 'Requirement Gathered' && (
                              <button
                                type="button"
                                onClick={() => handlePromptMove(lead, 'Quotation Sent')}
                                className="text-[11px] font-medium text-brand-700 hover:underline flex items-center gap-0.5"
                              >
                                Quotation <ArrowRight size={10} />
                              </button>
                            )}
                            {st === 'Quotation Sent' && (
                              <button
                                type="button"
                                onClick={() => handlePromptMove(lead, 'Negotiation')}
                                className="text-[11px] font-medium text-brand-700 hover:underline flex items-center gap-0.5"
                              >
                                Negotiation <ArrowRight size={10} />
                              </button>
                            )}
                            {st === 'Negotiation' && (
                              <Link
                                to={`/app/crm/leads/${lead.id}`}
                                className="text-[11px] font-semibold text-emerald-700 hover:underline flex items-center gap-0.5"
                              >
                                Convert to Won <ArrowRight size={10} />
                              </Link>
                            )}

                            {/* Mark Lost */}
                            {!isLost && (
                              <button
                                type="button"
                                onClick={() => handlePromptMove(lead, 'Lost')}
                                className="text-[11px] text-slate-400 hover:text-rose-600 ml-auto"
                              >
                                Mark Lost
                              </button>
                            )}

                            {/* Reopen Lost Lead */}
                            {isLost && (
                              <button
                                type="button"
                                onClick={() => handlePromptMove(lead, 'Contacted')}
                                className="text-[11px] font-medium text-brand-700 hover:underline flex items-center gap-1"
                              >
                                <RotateCcw size={10} /> Reopen
                              </button>
                            )}
                          </div>
                        )}
                      </Card>
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Stage Change Modal */}
      <Modal
        open={!!movingLead}
        onClose={() => setMovingLead(null)}
        title={`Move ${movingLead?.company_name} to ${destStage}`}
        size="sm"
      >
        <div className="space-y-4">
          {destStage === 'Lost' && (
            <>
              <Field label="Lost Reason" required>
                <Select
                  value={lostReason}
                  onChange={(e) => setLostReason(e.target.value)}
                  options={LOST_REASONS.map((r) => ({ label: r, value: r }))}
                />
              </Field>
              <Field label="Reason Details">
                <Input
                  value={lostDetails}
                  onChange={(e) => setLostDetails(e.target.value)}
                  placeholder="e.g. Uncompetitive rate on Karachi-Lahore run"
                />
              </Field>
            </>
          )}

          <Field label={destStage === 'Contacted' && movingLead?.stage === 'Lost' ? 'Reopen Reason / Notes' : 'Notes'}>
            <Textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Stage update notes..."
              rows={3}
            />
          </Field>
        </div>
        <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-4">
          <Button variant="secondary" onClick={() => setMovingLead(null)}>
            Cancel
          </Button>
          <Button variant="primary" loading={savingMove} onClick={handleConfirmMove}>
            Confirm Move
          </Button>
        </div>
      </Modal>

      <NewLeadModal
        open={showNew}
        onClose={() => setShowNew(false)}
        onCreated={loadPipeline}
      />
    </div>
  );
}
