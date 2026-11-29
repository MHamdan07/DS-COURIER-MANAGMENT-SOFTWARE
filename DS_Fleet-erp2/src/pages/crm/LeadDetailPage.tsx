import { useCallback, useEffect, useState } from 'react';
import { Link, useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  Mail,
  Phone,
  Calendar,
  CheckCircle2,
  AlertTriangle,
  User,
  Plus,
  Link as LinkIcon,
  UserCheck,
  MapPin,
  Truck,
  FileText,
  Pencil,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Select, Textarea, Field, Input } from '@/components/ui/Field';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { formatDate, formatDateTime, formatCurrency } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';
import { useAuth } from '@/lib/auth';
import { ApiError } from '@/lib/apiClient';
import { crmApi } from './crmApi';
import { ScheduleFollowupModal } from './components/ScheduleFollowupModal';
import { EditLeadModal } from './components/EditLeadModal';
import { CustomerModal } from '@/pages/customers/components/CustomerModal';
import {
  LEAD_STAGES,
  LOST_REASONS,
  type LeadDetail,
  type LeadStage,
  type DuplicateCheckResult,
} from './types';
import type { Customer } from '@/lib/masterdataApi';

export function LeadDetailPage() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { can } = useAuth();
  const { currencyCode } = getAppSettings();

  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Modals
  const [showEditModal, setShowEditModal] = useState(false);
  const [showFollowupModal, setShowFollowupModal] = useState(false);
  const [showStageModal, setShowStageModal] = useState(false);
  const [targetStage, setTargetStage] = useState<LeadStage>('Contacted');
  const [lostReason, setLostReason] = useState('Price too high');
  const [lostDetails, setLostDetails] = useState('');
  const [stageNotes, setStageNotes] = useState('');
  const [savingStage, setSavingStage] = useState(false);

  const [showNoteModal, setShowNoteModal] = useState(false);
  const [noteContent, setNoteContent] = useState('');
  const [savingNote, setSavingNote] = useState(false);

  // Convert to Customer Flow (§3.4)
  const [showConvertModal, setShowConvertModal] = useState(false);
  const [checkingDuplicates, setCheckingDuplicates] = useState(false);
  const [duplicateResult, setDuplicateResult] = useState<DuplicateCheckResult | null>(null);
  const [showCustomerModal, setShowCustomerModal] = useState(false);
  const [linkingCustomer, setLinkingCustomer] = useState(false);

  const loadLead = useCallback(() => {
    setLoading(true);
    crmApi
      .getLead(id)
      .then((data) => {
        setLead(data);
        setError(null);
      })
      .catch((err: Error) => {
        setError(err.message || 'Failed to load lead details.');
      })
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    loadLead();
  }, [loadLead]);

  const handleAddNote = async () => {
    if (!lead || !noteContent.trim()) return;
    setSavingNote(true);
    try {
      await crmApi.addNote(lead.id, noteContent.trim());
      toast({ type: 'success', title: 'Note added to lead history' });
      setNoteContent('');
      setShowNoteModal(false);
      loadLead();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not add note',
        description: err instanceof ApiError ? err.message : 'An error occurred.',
      });
    } finally {
      setSavingNote(false);
    }
  };

  const handleStageChangeRequest = (st: LeadStage) => {
    if (st === 'Won') {
      // Prompt conversion flow or customer link
      handleStartConvert();
      return;
    }
    setTargetStage(st);
    setLostReason('Price too high');
    setLostDetails('');
    setStageNotes('');
    setShowStageModal(true);
  };

  const handleConfirmStageChange = async () => {
    setSavingStage(true);
    try {
      const payload: {
        stage: LeadStage;
        lost_reason?: string;
        lost_reason_details?: string;
        notes?: string;
      } = {
        stage: targetStage,
        notes: stageNotes.trim() || undefined,
      };

      if (targetStage === 'Lost') {
        payload.lost_reason = lostReason;
        payload.lost_reason_details = lostDetails.trim();
      }

      await crmApi.changeStage(id, payload);
      toast({ type: 'success', title: `Stage moved to ${targetStage}` });
      setShowStageModal(false);
      loadLead();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not change stage',
        description: err instanceof ApiError ? err.message : 'An error occurred.',
      });
    } finally {
      setSavingStage(false);
    }
  };

  // Convert Flow Step 1: Duplicate check against ERP customers
  const handleStartConvert = async () => {
    if (!lead) return;
    setCheckingDuplicates(true);
    setShowConvertModal(true);
    try {
      const res = await crmApi.checkDuplicates({
        company_name: lead.company_name,
        email: lead.email || undefined,
        phone: lead.phone || undefined,
        exclude_lead_id: lead.id,
      });
      setDuplicateResult(res);
    } catch {
      setDuplicateResult(null);
    } finally {
      setCheckingDuplicates(false);
    }
  };

  // Convert Flow: Link to existing ERP customer
  const handleLinkExistingCustomer = async (customerId: string) => {
    setLinkingCustomer(true);
    try {
      await crmApi.linkCustomer(id, { customer_id: customerId, notes: 'Linked to existing customer account' });
      toast({ type: 'success', title: 'Lead linked to customer and marked as Won' });
      setShowConvertModal(false);
      loadLead();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to link customer',
        description: err instanceof ApiError ? err.message : 'An error occurred.',
      });
    } finally {
      setLinkingCustomer(false);
    }
  };

  // Convert Flow: Open existing ERP CustomerModal pre-filled
  const handleOpenNewCustomerForm = () => {
    setShowConvertModal(false);
    setShowCustomerModal(true);
  };

  // Convert Flow: When CustomerModal saves via existing masterdata API
  const handleCustomerCreated = async (savedCustomer: Customer) => {
    setShowCustomerModal(false);
    try {
      await crmApi.convertLead(id, {
        customer_id: savedCustomer.id,
        notes: `Converted to Customer ${savedCustomer.name} (${savedCustomer.customer_code})`,
      });
      toast({
        type: 'success',
        title: 'Lead successfully converted to Customer',
        description: `${savedCustomer.name} (${savedCustomer.customer_code}) created in review.`,
      });
      loadLead();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Lead conversion linking failed',
        description: err instanceof ApiError ? err.message : 'Could not link new customer.',
      });
    }
  };

  const handleToggleActivity = async (activityId: string) => {
    try {
      await crmApi.toggleActivityStatus(activityId);
      loadLead();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not toggle activity status',
        description: err instanceof ApiError ? err.message : 'An error occurred.',
      });
    }
  };

  if (loading) {
    return (
      <div className="p-8 text-center text-slate-400 text-sm">
        Loading commercial lead details...
      </div>
    );
  }

  if (error || !lead) {
    return (
      <div className="p-8 text-center text-rose-600 text-sm">
        {error || 'Lead not found.'}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={lead.company_name}
        description={`Lead Reference: ${lead.lead_no} · Contact: ${lead.contact_person} · Industry: ${lead.industry}`}
        breadcrumbs={[
          { label: 'CRM', to: '/app/crm' },
          { label: 'Leads', to: '/app/crm/leads' },
          { label: lead.lead_no },
        ]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate('/app/crm/leads')}>
              Back to Leads
            </Button>
            {can('crm:write') && (
              <Button variant="outline" size="sm" icon={Pencil} onClick={() => setShowEditModal(true)}>
                Edit Lead
              </Button>
            )}
            {can('crm:write') && (
              <Button variant="secondary" size="sm" icon={FileText} onClick={() => setShowNoteModal(true)}>
                Add Note
              </Button>
            )}
            {can('crm:convert') && lead.stage !== 'Won' && (
              <Button variant="primary" size="sm" icon={UserCheck} onClick={handleStartConvert}>
                Convert to Customer
              </Button>
            )}
            {lead.customer && (
              <Link
                to={`/app/customers/${lead.customer}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 shadow-xs"
              >
                <LinkIcon size={13} /> View Customer Account
              </Link>
            )}
          </div>
        }
      />

      {/* Stage Stepper Navigation Bar */}
      <Card className="p-4">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
            Pipeline Progression Stage
          </span>
          <span className="text-xs font-bold text-brand-900">
            Current Stage: <span className="text-brand-600">{lead.stage}</span>
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 md:grid-cols-7">
          {LEAD_STAGES.map((st) => {
            const isCurrent = lead.stage === st;
            return (
              <button
                key={st}
                type="button"
                onClick={() => handleStageChangeRequest(st)}
                disabled={isCurrent || !can('crm:write')}
                className={`rounded-lg border px-3 py-2 text-center text-xs font-semibold transition-all ${
                  isCurrent
                    ? 'border-brand-600 bg-brand-700 text-white shadow-sm cursor-default opacity-100'
                    : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                }`}
              >
                {st}
              </button>
            );
          })}
        </div>
        {lead.stage === 'Lost' && lead.lost_reason && (
          <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50/80 p-2.5 text-xs text-rose-900">
            <strong>Lost Reason:</strong> {lead.lost_reason}
            {lead.lost_reason_details && <span> — {lead.lost_reason_details}</span>}
          </div>
        )}
      </Card>

      {/* Two-Column Overview */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left Column: Lead Information & Freight Requirements */}
        <div className="space-y-6 lg:col-span-2">
          <Card className="p-5">
            <h3 className="mb-4 text-sm font-bold text-brand-950 uppercase tracking-wide">
              Freight Requirements & Commercial Scope
            </h3>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <p className="text-xs text-slate-400">Service Interest</p>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {lead.service_interest.length > 0 ? (
                    lead.service_interest.map((svc) => (
                      <span
                        key={svc}
                        className="inline-flex rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700"
                      >
                        {svc}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-400">—</span>
                  )}
                </div>
              </div>

              <div>
                <p className="text-xs text-slate-400">Expected Lanes / Corridors</p>
                <p className="mt-1 text-xs font-semibold text-slate-900 flex items-center gap-1">
                  <MapPin size={13} className="text-brand-600 shrink-0" />
                  {lead.expected_lanes || '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-400">Est. Monthly Trips</p>
                <p className="mt-1 text-xs font-semibold text-slate-900">
                  {(lead.est_monthly_trips ?? (lead as any).estimated_monthly_trips) !== null &&
                  (lead.est_monthly_trips ?? (lead as any).estimated_monthly_trips) !== undefined
                    ? `${lead.est_monthly_trips ?? (lead as any).estimated_monthly_trips} trips`
                    : '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-400">{`Est. Monthly Revenue (${currencyCode})`}</p>
                <p className="mt-1 text-xs font-bold text-brand-900">
                  {(lead.est_monthly_value ?? (lead as any).estimated_deal_value)
                    ? formatCurrency(parseFloat(lead.est_monthly_value ?? (lead as any).estimated_deal_value))
                    : '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-400">Preferred Vehicle Type</p>
                <p className="mt-1 text-xs font-semibold text-slate-900 flex items-center gap-1">
                  <Truck size={13} className="text-slate-500" />
                  {lead.vehicle_type_name || '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-400">Operating Branch</p>
                <p className="mt-1 text-xs font-semibold text-slate-900">
                  {lead.branch_name || '—'}
                </p>
              </div>
            </div>

            {lead.notes && (
              <div className="mt-5 border-t border-slate-100 pt-4">
                <p className="text-xs text-slate-400 font-semibold mb-1">Commercial Notes</p>
                <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">
                  {lead.notes}
                </p>
              </div>
            )}
          </Card>

          {/* Activities / Follow-ups Timeline */}
          <Card className="p-5">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-brand-950 uppercase tracking-wide">
                  Activities & Follow-ups
                </h3>
                <p className="text-xs text-slate-500">Scheduled client touchpoints, calls, and meetings.</p>
              </div>
              {can('crm:write') && (
                <Button
                  variant="outline"
                  size="sm"
                  icon={Plus}
                  onClick={() => setShowFollowupModal(true)}
                >
                  Log Activity
                </Button>
              )}
            </div>

            {lead.activities.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">
                No follow-ups or activities logged yet.
              </div>
            ) : (
              <div className="space-y-3">
                {lead.activities.map((act) => (
                  <div
                    key={act.id}
                    className="flex items-start justify-between rounded-lg border border-slate-100 bg-slate-50/60 p-3.5 transition-colors hover:bg-slate-50"
                  >
                    <div className="flex items-start gap-3">
                      <button
                        type="button"
                        onClick={() => handleToggleActivity(act.id)}
                        className={`mt-0.5 flex h-5 w-5 items-center justify-center rounded border transition-colors ${
                          act.status === 'done'
                            ? 'border-emerald-600 bg-emerald-600 text-white'
                            : 'border-slate-300 bg-white text-transparent hover:border-brand-500'
                        }`}
                      >
                        <CheckCircle2 size={13} />
                      </button>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-xs text-slate-900">{act.subject}</span>
                          <span className="rounded bg-slate-200/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-700">
                            {act.activity_type}
                          </span>
                          {act.is_overdue && (
                            <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                              Overdue
                            </span>
                          )}
                        </div>
                        {act.notes && (
                          <p className="mt-1 text-xs text-slate-600 whitespace-pre-wrap">{act.notes}</p>
                        )}
                        <div className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-400">
                          {act.due_at && (
                            <span className="flex items-center gap-1">
                              <Calendar size={11} /> Due: {formatDateTime(act.due_at)}
                            </span>
                          )}
                          {act.assigned_to_name && (
                            <span className="flex items-center gap-1">
                              <User size={11} /> {act.assigned_to_name}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        {/* Right Column: Contact Details & Stage History */}
        <div className="space-y-6">
          <Card className="p-5">
            <h3 className="mb-3 text-sm font-bold text-brand-950 uppercase tracking-wide">
              Lead Contact & Overview
            </h3>
            <div className="space-y-3 text-xs">
              <div>
                <p className="text-slate-400 font-medium">Contact Person</p>
                <p className="font-semibold text-slate-900 mt-0.5">{lead.contact_person}</p>
              </div>

              {lead.phone && (
                <div>
                  <p className="text-slate-400 font-medium">Phone</p>
                  <p className="font-semibold text-slate-900 mt-0.5 flex items-center gap-1">
                    <Phone size={12} className="text-brand-600" />
                    {lead.phone}
                  </p>
                </div>
              )}

              {lead.email && (
                <div>
                  <p className="text-slate-400 font-medium">Email</p>
                  <p className="font-semibold text-slate-900 mt-0.5 flex items-center gap-1 truncate">
                    <Mail size={12} className="text-brand-600 shrink-0" />
                    {lead.email}
                  </p>
                </div>
              )}

              <div>
                <p className="text-slate-400 font-medium">Lead Temperature</p>
                <span className="mt-0.5 inline-block font-semibold text-slate-900">{lead.temperature}</span>
              </div>

              <div>
                <p className="text-slate-400 font-medium">Lead Source</p>
                <span className="mt-0.5 inline-block text-slate-900">{lead.source}</span>
              </div>

              <div>
                <p className="text-slate-400 font-medium">Account Owner</p>
                <span className="mt-0.5 inline-block font-medium text-slate-900">
                  {lead.owner_name || 'Unassigned'}
                </span>
              </div>

              <div>
                <p className="text-slate-400 font-medium">Created On</p>
                <span className="mt-0.5 inline-block text-slate-600">{formatDate(lead.created_at)}</span>
              </div>
            </div>
          </Card>

          {/* Stage Progression History */}
          <Card className="p-5">
            <h3 className="mb-3 text-sm font-bold text-brand-950 uppercase tracking-wide">
              Stage History
            </h3>
            {lead.stage_history.length === 0 ? (
              <p className="text-xs text-slate-400">Initial stage New.</p>
            ) : (
              <div className="space-y-3 border-l-2 border-brand-200 pl-3">
                {lead.stage_history.map((hist) => {
                  const isSameStage = hist.from_stage === hist.to_stage;
                  let title = (
                    <span>
                      {hist.from_stage} → <span className="text-brand-700">{hist.to_stage}</span>
                    </span>
                  );
                  if (isSameStage) {
                    if (hist.notes?.startsWith('Owner changed from')) {
                      title = <span className="text-brand-700 font-semibold">Owner Reassigned</span>;
                    } else if (hist.notes?.startsWith('Updated:')) {
                      title = <span className="text-brand-700 font-semibold">Lead Updated</span>;
                    } else {
                      title = <span className="text-brand-700 font-semibold">Note</span>;
                    }
                  }

                  return (
                    <div key={hist.id} className="relative text-xs">
                      <div className="font-semibold text-slate-900">{title}</div>
                      {hist.lost_reason && (
                        <div className="text-rose-700 font-medium mt-0.5">Reason: {hist.lost_reason}</div>
                      )}
                      {hist.notes && (
                        <div className="text-slate-600 mt-0.5 whitespace-pre-wrap">
                          {isSameStage ? hist.notes : `"${hist.notes}"`}
                        </div>
                      )}
                      <div className="text-[11px] text-slate-400 mt-1">
                        {formatDateTime(hist.created_at)} · {hist.changed_by_name || 'User'}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      </div>

      {/* Stage Transition Dialog */}
      <Modal
        open={showStageModal}
        onClose={() => setShowStageModal(false)}
        title={`Move Stage to ${targetStage}`}
        subtitle="Update commercial pipeline position."
        size="sm"
      >
        <div className="space-y-4">
          {targetStage === 'Lost' && (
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
                  placeholder="e.g. Competitor quoted 15% cheaper on Jebel Ali lane"
                />
              </Field>
            </>
          )}

          <Field label="Stage Transition Notes">
            <Textarea
              value={stageNotes}
              onChange={(e) => setStageNotes(e.target.value)}
              placeholder="Add context or notes for this stage update..."
              rows={3}
            />
          </Field>
        </div>
        <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-4">
          <Button variant="secondary" onClick={() => setShowStageModal(false)}>
            Cancel
          </Button>
          <Button variant="primary" loading={savingStage} onClick={handleConfirmStageChange}>
            Confirm Move to {targetStage}
          </Button>
        </div>
      </Modal>

      {/* Convert to Customer Step 1 Modal (§3.4) */}
      <Modal
        open={showConvertModal}
        onClose={() => setShowConvertModal(false)}
        title="Convert Lead to ERP Customer"
        subtitle="Duplicate check against existing active customers."
        size="md"
      >
        <div className="space-y-4 text-xs">
          {checkingDuplicates ? (
            <p className="text-slate-500 py-4 text-center">Checking ERP customer accounts for matching names or contacts...</p>
          ) : duplicateResult && duplicateResult.customer_matches.length > 0 ? (
            <div>
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-amber-900 mb-4">
                <div className="flex items-center gap-2 font-semibold">
                  <AlertTriangle size={15} className="text-amber-600" /> Existing ERP Customer Match Found
                </div>
                <p className="mt-1 text-slate-600">
                  We found matching customer accounts in the ERP. You can link this lead to an existing customer or proceed to register a brand new customer.
                </p>
              </div>

              <div className="space-y-2 mb-4">
                {duplicateResult.customer_matches.map((c) => (
                  <div key={c.id} className="flex items-center justify-between border rounded-lg p-3 bg-white">
                    <div>
                      <p className="font-bold text-slate-900">{c.name}</p>
                      <p className="text-slate-500 text-[11px]">Code: {c.customer_code} · NTN / STRN: {(c as any).ntn || (c as any).strn || c.tax_registration_no || 'N/A'}</p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      loading={linkingCustomer}
                      onClick={() => handleLinkExistingCustomer(c.id)}
                    >
                      Link & Set Won
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-emerald-900">
              <p className="font-semibold">No matching customer found.</p>
              <p className="mt-1 text-slate-600">
                You can create a new customer record now. The standard ERP form will open pre-filled with this lead's company and contact details.
              </p>
            </div>
          )}

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <Button variant="secondary" onClick={() => setShowConvertModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" icon={Plus} onClick={handleOpenNewCustomerForm}>
              Create New Customer Form
            </Button>
          </div>
        </div>
      </Modal>

      {/* Existing ERP CustomerModal pre-filled unchanged (§3.4) */}
      <CustomerModal
        open={showCustomerModal}
        onClose={() => setShowCustomerModal(false)}
        onSaved={handleCustomerCreated}
        initialValues={{
          name: lead.company_name,
          owner_branch: lead.branch || undefined,
        }}
      />

      <ScheduleFollowupModal
        open={showFollowupModal}
        onClose={() => setShowFollowupModal(false)}
        leadId={lead.id}
        onScheduled={loadLead}
      />

      {showEditModal && lead && (
        <EditLeadModal
          open={showEditModal}
          onClose={() => setShowEditModal(false)}
          lead={lead}
          onUpdated={loadLead}
        />
      )}

      {/* Add Note Modal (CRM-11) */}
      <Modal
        open={showNoteModal}
        onClose={() => setShowNoteModal(false)}
        title={`Add Note to ${lead?.company_name}`}
        size="sm"
      >
        <div className="space-y-4">
          <Field label="Commercial Note / Update" required>
            <Textarea
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              placeholder="Enter client updates, meeting notes, commitments..."
              rows={4}
              required
            />
          </Field>
        </div>
        <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-4">
          <Button variant="secondary" onClick={() => setShowNoteModal(false)}>
            Cancel
          </Button>
          <Button variant="primary" loading={savingNote} onClick={handleAddNote}>
            Save Note
          </Button>
        </div>
      </Modal>
    </div>
  );
}
