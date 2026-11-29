import { api } from './apiClient';

export interface DigestBranch {
  id: string;
  name: string;
  code: string;
}

export interface DigestItem {
  exception_id: string;
  type: string;
  ref: string;
  source_label?: string | null;
  vehicle_code: string | null;
  reason: string;
  amount: number | null;
  created_at: string;
  age_days: number;
}

export interface DigestSummary {
  raised: number;
  resolved: number;
  open: number;
  old_pending: number;
}

export interface UnavailableFeature {
  type: string;
  label: string;
  new_count: number;
}

export interface TopVehicle {
  vehicle_code: string;
  count: number;
  vehicle_id?: string | null;
}

export interface DigestItemLink {
  exception_id: string;
  source_type: string | null;
  source_id: string | null;
  job_id: string | null;
  trip_id: string | null;
  vehicle_id: string | null;
  display_ref?: string | null;
  source_label?: string | null;
}

export interface OpenByTypeItem {
  count: number;
  items: DigestItem[];
}

export interface DigestFacts {
  version: number;
  digest_date: string;
  branch_id: string | null;
  generated_at: string;
  summary: DigestSummary;
  old_pending: {
    count: number;
    items: DigestItem[];
  };
  open_by_type: Record<string, OpenByTypeItem>;
  top_vehicles: TopVehicle[];
  resolved: {
    count: number;
    items: DigestItem[];
  };
  unavailable_features: UnavailableFeature[];
}

export interface DailyDigest {
  id: string;
  digest_date: string;
  branch: DigestBranch | null;
  generated_at: string | null;
  status: 'generated' | 'failed';
  facts: DigestFacts;
  text: string;
  email_status?: 'not_sent' | 'sent' | 'skipped' | 'failed';
  email_error?: string;
  email_recipient_count?: number;
}

export interface DailyDigestDetail extends DailyDigest {
  live_status: Record<string, 'open' | 'resolved' | 'missing'>;
  links?: Record<string, DigestItemLink>;
}

export interface DigestSettings {
  id: string;
  company_id: string;
  enabled: boolean;
  send_time: string; // "HH:MM"
  timezone: string;
  email_enabled: boolean;
  recipient_roles: string[];
  unavailable_feature_types: Record<string, string>;
}

export interface DigestSettingsOptions {
  exception_types: Array<{ value: string; label: string }>;
  roles: Array<{ code: string; name: string }>;
}

export const digestApi = {
  list: (params?: { date?: string; branch?: string }, signal?: AbortSignal) =>
    api.get<DailyDigest[]>('/digest/', params, signal),

  getDetail: (id: string, signal?: AbortSignal) =>
    api.get<DailyDigestDetail>(`/digest/${id}/`, undefined, signal),

  getAvailableDates: (params?: { branch?: string }, signal?: AbortSignal) =>
    api.get<string[]>('/digest/dates/', params, signal),

  getSettings: (signal?: AbortSignal) =>
    api.get<DigestSettings>('/digest/settings/', undefined, signal),

  updateSettings: (data: Partial<DigestSettings>, signal?: AbortSignal) =>
    api.patch<DigestSettings>('/digest/settings/', data, signal),

  getSettingsOptions: (signal?: AbortSignal) =>
    api.get<DigestSettingsOptions>('/digest/settings/options/', undefined, signal),
};

