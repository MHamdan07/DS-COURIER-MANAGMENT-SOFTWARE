/** Logistics CRM TypeScript models mirroring the Django DRF backend. */

export type ProductInterest = 'ERP Suite' | 'FBR Invoicing' | 'Cloud & AI' | 'Other';

export const LEAD_STAGES = [
  'New',
  'Contacted',
  'Requirement Gathered',
  'Quotation Sent',
  'Negotiation',
  'Won',
  'Lost',
] as const;
export type LeadStage = (typeof LEAD_STAGES)[number];

export const LEAD_TEMPERATURES = ['Cold', 'Warm', 'Hot'] as const;
export type LeadTemperature = (typeof LEAD_TEMPERATURES)[number];

export const LEAD_INDUSTRIES = [
  'FMCG',
  'Construction',
  'Retail',
  'Oil & Gas',
  'Other',
] as const;
export type LeadIndustry = (typeof LEAD_INDUSTRIES)[number];

export const SERVICE_INTERESTS = [
  'FTL',
  'Container Haulage',
  'Dedicated/Rental',
  'Warehousing',
  'Other',
] as const;
export type ServiceInterest = (typeof SERVICE_INTERESTS)[number];

export const LEAD_SOURCES = [
  'Referral',
  'Website',
  'Cold Call',
  'Existing Customer',
  'Tender',
  'Other',
] as const;
export type LeadSource = (typeof LEAD_SOURCES)[number];

export const LOST_REASONS = [
  'Price too high',
  'Competitor',
  'Service area not covered',
  'No response',
  'Requirement cancelled',
  'Other',
] as const;
export type LostReason = (typeof LOST_REASONS)[number];

export const ACTIVITY_TYPES = [
  'Call',
  'Meeting',
  'Email',
  'Site Visit',
  'Task',
] as const;
export type ActivityType = (typeof ACTIVITY_TYPES)[number];

export interface LeadListItem {
  id: string;
  lead_no: string;
  company_name: string;
  contact_person: string;
  phone: string | null;
  email: string | null;
  industry: LeadIndustry;
  source: LeadSource;
  temperature: LeadTemperature;
  stage: LeadStage;
  est_monthly_trips: number | null;
  est_monthly_value: string | null;
  owner: string | null;
  owner_name: string | null;
  branch: string | null;
  branch_name: string | null;
  customer: string | null;
  customer_code: string | null;
  customer_name: string | null;
  converted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LeadStageHistoryItem {
  id: string;
  from_stage: string;
  to_stage: string;
  changed_by: string | null;
  changed_by_name: string | null;
  notes: string;
  lost_reason: string;
  created_at: string;
}

export interface ActivityItem {
  id: string;
  lead: string | null;
  lead_no: string | null;
  lead_name: string | null;
  customer: string | null;
  customer_code: string | null;
  customer_name: string | null;
  activity_type: ActivityType;
  subject: string;
  due_at: string | null;
  assigned_to: string | null;
  assigned_to_name: string | null;
  notes: string;
  status: 'open' | 'done';
  is_overdue: boolean;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LeadDetail extends LeadListItem {
  service_interest: string[];
  expected_lanes: string;
  vehicle_type: string | null;
  vehicle_type_name: string | null;
  lost_reason: LostReason | null;
  lost_reason_details: string;
  notes: string;
  stage_history: LeadStageHistoryItem[];
  activities: ActivityItem[];
}

export interface DuplicateCheckResult {
  has_duplicates: boolean;
  lead_matches: Array<{
    id: string;
    lead_no: string;
    company_name: string;
    contact_person: string;
    email: string | null;
    phone: string | null;
    stage: string;
    temperature: string;
    owner_name: string | null;
  }>;
  customer_matches: Array<{
    id: string;
    customer_code: string;
    name: string;
    tax_registration_no: string | null;
    status: string;
    email: string | null;
    phone: string | null;
  }>;
}

export interface CRMOverviewKPIs {
  total_leads: number;
  new_leads_30d: number;
  hot_leads: number;
  pending_followups: number;
  overdue_followups: number;
  won_leads_30d: number;
  conversion_rate_pct: number;
  pipeline_value_aed: string;
}

export interface PipelineStageSummary {
  stage: LeadStage;
  count: number;
  total_value: number;
  leads: LeadListItem[];
}

export interface Customer360Data {
  header: {
    id: string;
    code: string;
    name: string;
    tax_registration_no: string | null;
    ntn?: string | null;
    strn?: string | null;
    cnic?: string | null;
    status: string;
    payment_terms_days: number | null;
    billing_cycle: string;
    email: string | null;
    phone: string | null;
    branch_name: string | null;
    credit_limit: string | null;
    outstanding_ar: string | null;
    available_credit: string | null;
    can_view_finance: boolean;
  };
  contacts: Array<{
    id: string;
    name: string;
    contact_role: string;
    email: string | null;
    phone: string | null;
  }>;
  contracts: Array<{
    id: string;
    contract_code: string;
    title: string;
    contract_type: string;
    status: string;
    start_date: string | null;
    end_date: string | null;
    active_rate_card: {
      id: string;
      code: string;
      status: string;
      label?: string;
      tariff_display?: string;
    } | null;
  }>;
  recent_rrrs: Array<{
    id: string;
    rrr_number: string;
    status: string;
    created_at: string;
  }>;
  recent_jobs: Array<{
    id: string;
    job_number: string;
    status: string;
    created_at: string;
  }>;
  recent_trips: Array<{
    id: string;
    trip_number: string;
    status: string;
    origin: string;
    destination: string;
    started_at: string | null;
  }>;
  recent_invoices: Array<{
    id: string;
    invoice_number: string;
    status: string;
    total_amount: string;
    due_date: string | null;
    created_at: string;
  }>;
  ar_aging: Record<string, any> | null;
  linked_leads: Array<{
    id: string;
    lead_no: string;
    company_name: string;
    stage: string;
    temperature: string;
    est_monthly_value: string | null;
    converted_at: string | null;
  }>;
  linked_activities: Array<{
    id: string;
    activity_type: string;
    subject: string;
    status: string;
    due_at: string | null;
    notes: string;
  }>;
}
