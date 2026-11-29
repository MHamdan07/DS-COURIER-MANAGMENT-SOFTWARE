import { api } from './apiClient';

export interface PaginatedResponse<T> {
  count: number;
  next?: string | null;
  previous?: string | null;
  results: T[];
}

export function extractResults<T>(res: PaginatedResponse<T> | T[] | undefined | null): T[] {
  if (!res) return [];
  if (Array.isArray(res)) return res;
  return res.results || [];
}

export function extractCount<T>(res: PaginatedResponse<T> | T[] | undefined | null): number {
  if (!res) return 0;
  if (Array.isArray(res)) return res.length;
  return res.count ?? res.results?.length ?? 0;
}

export interface PlatformUser {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  department?: string | null;
  department_name?: string | null;
  status: 'active' | 'suspended' | 'inactive' | 'invited' | 'revoked';
  must_change_password?: boolean;
  created_at: string;
  updated_at: string;
}

export interface PlatformRole {
  id: string;
  code: string;
  name: string;
  is_system: boolean;
  status: string;
  permissions?: string[];
  created_at?: string;
  updated_at?: string;
}

export interface PlatformPermission {
  id: string;
  code: string;
  module: string;
  action: string;
  created_at?: string;
  updated_at?: string;
}

export interface UserRoleAssignment {
  id: string;
  user: string;
  user_email?: string;
  role: string;
  role_name?: string;
  company: string;
  company_name?: string;
  branch?: string | null;
  branch_name?: string | null;
  department?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface AuditLog {
  id: string;
  company?: string;
  branch?: string | null;
  user?: string | null;
  user_email?: string | null;
  user_name?: string | null;
  action: string;
  entity_type: string;
  readable_entity_type?: string;
  entity_id: string;
  document_number?: string;
  old_values?: Record<string, unknown> | null;
  new_values?: Record<string, unknown> | null;
  ip_address?: string | null;
  created_at: string;
}


export interface LoginHistory {
  id: string;
  user?: string | null;
  user_email?: string | null;
  success: boolean;
  ip_address?: string | null;
  user_agent?: string | null;
  created_at: string;
}

export interface IntegrationEvent {
  id: string;
  company?: string | null;
  integration: 'tracker' | 'oracle' | 'fuel' | string;
  direction: 'in' | 'out';
  event_type: string;
  entity_type?: string | null;
  entity_id?: string | null;
  status: 'success' | 'failed' | string;
  error_message?: string | null;
  occurred_at: string;
  created_at: string;
}

export interface Company {
  id: string;
  code: string;
  name: string;
  tax_registration_no?: string | null;
  ntn?: string | null;
  strn?: string | null;
  base_currency?: string;
  base_currency_code?: string;
  fiscal_year_start_month?: number;
  status?: string;
  bank_name?: string | null;
  bank_account_title?: string | null;
  bank_account_no?: string | null;
  bank_iban?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface Branch {
  id: string;
  company: string;
  business_unit?: string | null;
  parent_branch?: string | null;
  code: string;
  name: string;
  province?: string | null;
  branch_type?: string;
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface Department {
  id: string;
  company: string;
  code: string;
  name: string;
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface CostCentre {
  id: string;
  company: string;
  business_unit?: string | null;
  code: string;
  name: string;
  oracle_ref?: string | null;
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface FinancialPeriod {
  id: string;
  company: string;
  fiscal_year: number;
  period_no: number;
  start_date: string;
  end_date: string;
  status: 'open' | 'closed';
  name?: string;
  entries_count?: number;
  created_at?: string;
  updated_at?: string;
}

export interface TaxCode {
  id: string;
  company: string;
  code: string;
  name: string;
  tax_authority?: string;
  rate_percent: number | string;
  valid_from?: string | null;
  valid_to?: string | null;
  status: string;
  is_locked?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface TaxCodeInvoiceItem {
  line_id: string;
  invoice_id: string;
  invoice_no: string;
  invoice_date: string | null;
  customer_id: string | null;
  customer_name: string;
  status: string;
  line_description: string;
  taxable_amount: string;
  tax_rate: string;
  tax_amount: string;
  line_total: string;
}



export interface NumberSequence {
  id: string;
  company: string;
  branch?: string | null;
  document_type: string;
  prefix: string;
  next_number: number;
  padding: number;
  reset_policy: 'never' | 'yearly';
  fiscal_year?: number | null;
  created_at?: string;
  updated_at?: string;
}

export interface ApprovalRule {
  id: string;
  company: string;
  document_type: string;
  min_amount: number | string;
  max_amount?: number | string | null;
  level: number;
  approver_type?: 'role' | 'department' | 'user';
  approver_role?: string | null;
  approver_role_code?: string;
  approver_role_name?: string;
  approver_department?: string | null;
  approver_department_name?: string;
  approver_user?: string | null;
  approver_user_name?: string;
  approver_scope: 'same_branch' | 'company';
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface Setting {
  id: string;
  company?: string | null;
  setting_key: string;
  setting_value: unknown;
  created_at?: string;
  updated_at?: string;
}

export interface Currency {
  id: string;
  code: string;
  name: string;
  decimal_places: number;
  created_at?: string;
  updated_at?: string;
}

export const adminApi = {
  currencies: {
    list: () => api.get<PaginatedResponse<Currency> | Currency[]>('/platform/currencies/'),
  },
  users: {
    list: (params?: { search?: string; status?: string; department?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<PlatformUser> | PlatformUser[]>('/platform/users/', params),
    get: (id: string) => api.get<PlatformUser>(`/platform/users/${id}/`),
    update: (id: string, data: Partial<PlatformUser>) => api.patch<PlatformUser>(`/platform/users/${id}/`, data),
    invite: (data: {
      email: string;
      full_name: string;
      phone?: string;
      department?: string;
      company?: string;
      roles?: string[];
      role_assignments?: Array<{ role_id: string; branch_id?: string }>;
      temp_password?: string;
    }) => api.post<PlatformUser>('/platform/users/invite/', data),
    suspend: (id: string) => api.post<PlatformUser>(`/platform/users/${id}/suspend/`),
    reactivate: (id: string) => api.post<PlatformUser>(`/platform/users/${id}/reactivate/`),
    resendInvite: (id: string) => api.post<{ status: string; message: string }>(`/platform/users/${id}/resend-invite/`, {}),
    resetPassword: (id: string) => api.post<{ status: string; message: string; temporary_password?: string }>(`/platform/users/${id}/reset-password/`, {}),
    revokeInvite: (id: string) => api.post<{ status: string; message: string }>(`/platform/users/${id}/revoke-invite/`, {}),
  },

  roles: {
    list: () => api.get<PaginatedResponse<PlatformRole> | PlatformRole[]>('/platform/roles/'),
    get: (id: string) => api.get<PlatformRole>(`/platform/roles/${id}/`),
    togglePermission: (id: string, data: { permission_code: string; granted: boolean; note?: string }) =>
      api.post<{
        detail: string;
        role: PlatformRole;
        permission_code: string;
        granted: boolean;
        warning?: string | null;
        warnings?: string[];
      }>(`/platform/roles/${id}/toggle-permission/`, data),
  },
  permissions: {
    list: (params?: { page_size?: number }) =>
      api.get<PaginatedResponse<PlatformPermission> | PlatformPermission[]>('/platform/permissions/', params),
  },
  userRoleAssignments: {
    list: (params?: { user?: string }) =>
      api.get<PaginatedResponse<UserRoleAssignment> | UserRoleAssignment[]>('/platform/user-role-assignments/', params),
    create: (data: {
      user: string;
      role: string;
      company: string;
      branch?: string | null;
      department?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
    }) => api.post<UserRoleAssignment>('/platform/user-role-assignments/', data),
    delete: (id: string) => api.del<void>(`/platform/user-role-assignments/${id}/`),
  },
  auditLogs: {
    list: (params?: {
      user?: string;
      action?: string;
      entity_type?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<AuditLog> | AuditLog[]>('/platform/audit-logs/', params),
  },
  loginHistory: {
    list: (params?: { user?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<LoginHistory> | LoginHistory[]>('/platform/login-history/', params),
  },
  integrationEvents: {
    list: (params?: { integration?: string; status?: string; page?: number; page_size?: number }) =>
      api.get<PaginatedResponse<IntegrationEvent> | IntegrationEvent[]>('/platform/integration-events/', params),
  },
  companies: {
    list: () => api.get<PaginatedResponse<Company> | Company[]>('/platform/companies/'),
    get: (id: string) => api.get<Company>(`/platform/companies/${id}/`),
    update: (id: string, data: Partial<Company>) => api.patch<Company>(`/platform/companies/${id}/`, data),
  },
  branches: {
    list: () => api.get<PaginatedResponse<Branch> | Branch[]>('/platform/branches/'),
    create: (data: Partial<Branch>) => api.post<Branch>('/platform/branches/', data),
    update: (id: string, data: Partial<Branch>) => api.patch<Branch>(`/platform/branches/${id}/`, data),
    delete: (id: string) => api.del<void>(`/platform/branches/${id}/`),
  },
  departments: {
    list: () => api.get<PaginatedResponse<Department> | Department[]>('/platform/departments/'),
    create: (data: Partial<Department>) => api.post<Department>('/platform/departments/', data),
    update: (id: string, data: Partial<Department>) => api.patch<Department>(`/platform/departments/${id}/`, data),
    delete: (id: string) => api.del<void>(`/platform/departments/${id}/`),
  },
  costCentres: {
    list: () => api.get<PaginatedResponse<CostCentre> | CostCentre[]>('/platform/cost-centres/'),
    create: (data: Partial<CostCentre>) => api.post<CostCentre>('/platform/cost-centres/', data),
    update: (id: string, data: Partial<CostCentre>) => api.patch<CostCentre>(`/platform/cost-centres/${id}/`, data),
    delete: (id: string) => api.del<void>(`/platform/cost-centres/${id}/`),
  },
  financialPeriods: {
    list: () => api.get<PaginatedResponse<FinancialPeriod> | FinancialPeriod[]>('/platform/financial-periods/'),
    create: (data: Partial<FinancialPeriod>) => api.post<FinancialPeriod>('/platform/financial-periods/', data),
    update: (id: string, data: Partial<FinancialPeriod>) => api.patch<FinancialPeriod>(`/platform/financial-periods/${id}/`, data),
  },
  taxCodes: {
    list: () => api.get<PaginatedResponse<TaxCode> | TaxCode[]>('/platform/tax-codes/'),
    create: (data: Partial<TaxCode>) => api.post<TaxCode>('/platform/tax-codes/', data),
    update: (id: string, data: Partial<TaxCode>) => api.patch<TaxCode>(`/platform/tax-codes/${id}/`, data),
    delete: (id: string) => api.del<void>(`/platform/tax-codes/${id}/`),
    invoices: (id: string, signal?: AbortSignal) =>
      api.get<TaxCodeInvoiceItem[]>(`/platform/tax-codes/${id}/invoices/`, undefined, signal),
  },
  numberSequences: {
    list: () => api.get<PaginatedResponse<NumberSequence> | NumberSequence[]>('/platform/number-sequences/'),
    create: (data: Partial<NumberSequence>) => api.post<NumberSequence>('/platform/number-sequences/', data),
    update: (id: string, data: Partial<NumberSequence>) => api.patch<NumberSequence>(`/platform/number-sequences/${id}/`, data),
    delete: (id: string) => api.del<void>(`/platform/number-sequences/${id}/`),
  },
  approvalRules: {
    list: () => api.get<PaginatedResponse<ApprovalRule> | ApprovalRule[]>('/platform/approval-rules/'),
    create: (data: Partial<ApprovalRule>) => api.post<ApprovalRule>('/platform/approval-rules/', data),
    update: (id: string, data: Partial<ApprovalRule>) => api.patch<ApprovalRule>(`/platform/approval-rules/${id}/`, data),
    delete: (id: string) => api.del<void>(`/platform/approval-rules/${id}/`),
  },
  settings: {
    list: () => api.get<PaginatedResponse<Setting> | Setting[]>('/platform/settings/'),
    create: (data: Partial<Setting>) => api.post<Setting>('/platform/settings/', data),
    update: (id: string, data: Partial<Setting>) => api.patch<Setting>(`/platform/settings/${id}/`, data),
  },
  modules: {
    toggleCrm: (enabled: boolean) =>
      api.post<{ module: string; crm_enabled: boolean }>('/platform/modules/crm/toggle/', { enabled }),
  },
  systemParameters: {
    getRequirePasswordChange: () =>
      api.get<{ key: string; required: boolean }>('/platform/system-parameters/require-password-change/'),
    toggleRequirePasswordChange: (enabled: boolean) =>
      api.post<{ key: string; required: boolean }>('/platform/system-parameters/require-password-change/', { enabled }),
  },
};
