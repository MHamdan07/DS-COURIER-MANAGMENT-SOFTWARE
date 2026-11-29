import { api } from '@/lib/apiClient';
import type {
  LeadListItem,
  LeadDetail,
  ActivityItem,
  DuplicateCheckResult,
  CRMOverviewKPIs,
  PipelineStageSummary,
  Customer360Data,
  LeadStage,
} from './types';

export interface LeadFilterQuery {
  stage?: string;
  temperature?: string;
  owner?: string;
  source?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

export const crmApi = {
  // Leads
  listLeads: (params?: LeadFilterQuery, signal?: AbortSignal) =>
    api.get<{
      count: number;
      next: string | null;
      previous: string | null;
      results: LeadListItem[];
      summary?: {
        total_leads: number;
        hot_leads: number;
        open_pipeline_value: string;
        overdue_followups: number;
      };
    }>('/crm/leads/', params as Record<string, string | number | undefined>, signal),

  getLead: (id: string, signal?: AbortSignal) =>
    api.get<LeadDetail>(`/crm/leads/${id}/`, undefined, signal),

  createLead: (data: Record<string, unknown>) =>
    api.post<LeadDetail>('/crm/leads/', data),

  updateLead: (id: string, data: Record<string, unknown>) =>
    api.patch<LeadDetail>(`/crm/leads/${id}/`, data),

  deleteLead: (id: string) =>
    api.del<{ success: boolean }>(`/crm/leads/${id}/`),

  changeStage: (id: string, payload: { stage: LeadStage; lost_reason?: string; lost_reason_details?: string; notes?: string }) =>
    api.post<LeadDetail>(`/crm/leads/${id}/stage/`, payload),

  addNote: (leadId: string, notes: string) =>
    api.post<{ status: string }>(`/crm/leads/${leadId}/add-note/`, { notes }),

  checkDuplicates: (params: { company_name?: string; email?: string; phone?: string; exclude_lead_id?: string }) =>
    api.get<DuplicateCheckResult>('/crm/leads/check-duplicates/', params),

  linkCustomer: (id: string, payload: { customer_id: string; notes?: string }) =>
    api.post<LeadDetail>(`/crm/leads/${id}/link-customer/`, payload),

  convertLead: (id: string, payload: { customer_id: string; notes?: string }) =>
    api.post<LeadDetail>(`/crm/leads/${id}/convert/`, payload),

  getPipeline: async (signal?: AbortSignal): Promise<Record<string, PipelineStageSummary>> => {
    const res = await api.get<any>('/crm/leads/pipeline/', undefined, signal);
    const data = res && res.stages && typeof res.stages === 'object' ? res.stages : res && typeof res === 'object' ? res : {};
    const normalized: Record<string, PipelineStageSummary> = {};
    for (const [k, v] of Object.entries(data)) {
      const stageObj = v as any;
      normalized[k] = {
        stage: stageObj?.stage || (k as any),
        count: Number(stageObj?.count || 0),
        total_value: Number(stageObj?.total_monthly_value || stageObj?.total_value || 0),
        leads: Array.isArray(stageObj?.leads) ? stageObj.leads : [],
      };
    }
    return normalized;
  },

  getUsers: async (
    params?: { include_user_id?: string } | string,
    signal?: AbortSignal
  ): Promise<Array<{ id: string; name: string; email: string }>> => {
    const queryParams: Record<string, string | undefined> = {};
    if (typeof params === 'string') {
      queryParams.include_user_id = params;
    } else if (params?.include_user_id) {
      queryParams.include_user_id = params.include_user_id;
    }
    const list = await api.get<Array<{ id: string; email: string; full_name: string }>>(
      '/crm/users/',
      queryParams,
      signal
    );
    return (list || []).map((u) => ({
      id: u.id,
      name: u.full_name || u.email,
      email: u.email,
    }));
  },

  // Activities & Follow-ups
  listActivities: async (
    params?: {
      lead_id?: string;
      customer_id?: string;
      status?: string;
      activity_type?: string;
      assigned_to?: string;
      overdue?: boolean;
      tab?: string;
    },
    signal?: AbortSignal
  ): Promise<ActivityItem[]> => {
    const res = await api.get<any>(
      '/crm/activities/',
      params as Record<string, string | number | boolean | undefined>,
      signal
    );
    if (Array.isArray(res)) return res;
    if (res && Array.isArray(res.results)) return res.results;
    return [];
  },

  createActivity: (data: Record<string, unknown>) =>
    api.post<ActivityItem>('/crm/activities/', data),

  updateActivity: (id: string, data: Record<string, unknown>) =>
    api.patch<ActivityItem>(`/crm/activities/${id}/`, data),

  toggleActivityStatus: (id: string) =>
    api.post<ActivityItem>(`/crm/activities/${id}/toggle-status/`),

  deleteActivity: (id: string) =>
    api.del<{ success: boolean }>(`/crm/activities/${id}/`),

  // Overview KPIs
  getOverview: (signal?: AbortSignal) =>
    api.get<CRMOverviewKPIs>('/crm/overview/', undefined, signal),

  // Customer 360 View
  getCustomer360: (customerId: string, signal?: AbortSignal) =>
    api.get<Customer360Data>(`/crm/customers/${customerId}/360/`, undefined, signal),
};
