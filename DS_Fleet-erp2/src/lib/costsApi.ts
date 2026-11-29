import { api } from './apiClient';
import type { components } from './api-types';

export type FuelTransaction = components['schemas']['FuelTransaction'] & {
  posting_status?: string | null;
  posting_error?: string | null;
  posting_id?: string | null;
  control_flags?: string[];
};
export type FuelTransactionRequest = components['schemas']['FuelTransactionRequest'];
export type PatchedFuelTransactionRequest = components['schemas']['PatchedFuelTransactionRequest'];

export type Expense = components['schemas']['Expense'] & {
  is_date_outside_trip_window?: boolean;
  control_flags?: string[];
  posting_status?: string | null;
  posting_error?: string | null;
  posting_id?: string | null;
};
export type ExpenseRequest = components['schemas']['ExpenseRequest'];
export type PatchedExpenseRequest = components['schemas']['PatchedExpenseRequest'];

export type ExpenseCategory = components['schemas']['ExpenseCategory'] & {
  pl_bucket?: 'fuel' | 'tolls' | 'driver' | 'maintenance' | 'tyres' | 'other' | string | null;
};
export type ExpenseCategoryRequest = components['schemas']['ExpenseCategoryRequest'];
export type ExpensePolicy = components['schemas']['ExpensePolicy'];
export type ExpensePolicyRequest = components['schemas']['ExpensePolicyRequest'];

export interface DriverAdvance {
  readonly id: string;
  company: string;
  readonly advance_no: string;
  driver: string;
  trip?: string | null;
  amount: string;
  readonly issued_at: string;
  readonly issued_by?: string | null;
  settled_amount: string;
  readonly status: 'open' | 'settled';
  readonly remaining_balance?: string;
  readonly balance?: string;
  readonly created_at: string;
  readonly updated_at: string;
}

export interface DriverAdvanceRequest {
  company: string;
  driver: string;
  trip?: string | null;
  amount: string;
}

export interface Incentive {
  readonly id: string;
  company: string;
  driver: string;
  trip?: string | null;
  incentive_date: string;
  incentive_type: string;
  amount: string;
  status: 'draft' | 'submitted' | 'approved' | 'rejected';
  readonly created_at: string;
  readonly updated_at: string;
}

export interface IncentiveRequest {
  company: string;
  driver: string;
  trip?: string | null;
  incentive_date: string;
  incentive_type: string;
  amount: string;
}

export interface CostAllocation {
  readonly id: string;
  company: string;
  financial_period: string;
  source_type: 'overhead' | 'expense';
  source?: string | null;
  cost_centre?: string | null;
  vehicle: string;
  amount: string;
  basis: 'km' | 'trips' | 'fixed';
  readonly created_at: string;
  readonly updated_at: string;
}

export interface CostAllocationRequest {
  company_id: string;
  financial_period_id: string;
  source_type: 'overhead' | 'expense';
  basis: 'km' | 'trips' | 'fixed';
  amount?: string | null;
  source_id?: string | null;
  cost_centre_id?: string | null;
}

export interface CostCentre {
  readonly id: string;
  company: string;
  code: string;
  name: string;
  status?: 'active' | 'inactive';
}

export interface FinancialPeriod {
  readonly id: string;
  company: string;
  period_no: string;
  name: string;
  start_date: string;
  end_date: string;
  status: 'open' | 'closed' | 'locked';
  readonly created_at: string;
  readonly updated_at: string;
}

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

export const costsApi = {
  fuel: {
    list: (
      params?: {
        vehicle?: string;
        driver?: string;
        trip?: string;
        status?: string;
        page?: number;
        page_size?: number;
        search?: string;
      },
      signal?: AbortSignal,
    ) =>
      api.get<PaginatedResponse<FuelTransaction> | FuelTransaction[]>(
        '/costs/fuel/',
        params,
        signal,
      ),
    get: (id: string, signal?: AbortSignal) =>
      api.get<FuelTransaction>(`/costs/fuel/${id}/`, undefined, signal),
    create: (body: FuelTransactionRequest, headers?: Record<string, string>) =>
      api.post<FuelTransaction>('/costs/fuel/', body, undefined, headers),
    update: (id: string, body: PatchedFuelTransactionRequest) =>
      api.patch<FuelTransaction>(`/costs/fuel/${id}/`, body),
    submit: (id: string) =>
      api.post<FuelTransaction>(`/costs/fuel/${id}/submit/`),
    delete: (id: string) =>
      api.del<void>(`/costs/fuel/${id}/`),
  },

  expenses: {
    list: (
      params?: {
        expense_category?: string;
        category?: string;
        trip?: string;
        driver?: string;
        vehicle?: string;
        status?: string;
        page?: number;
        page_size?: number;
        search?: string;
      },
      signal?: AbortSignal,
    ) =>
      api.get<PaginatedResponse<Expense> | Expense[]>(
        '/costs/expenses/',
        params,
        signal,
      ),
    get: (id: string, signal?: AbortSignal) =>
      api.get<Expense>(`/costs/expenses/${id}/`, undefined, signal),
    create: (body: ExpenseRequest, headers?: Record<string, string>) =>
      api.post<Expense>('/costs/expenses/', body, undefined, headers),
    update: (id: string, body: PatchedExpenseRequest) =>
      api.patch<Expense>(`/costs/expenses/${id}/`, body),
    submit: (id: string) =>
      api.post<Expense>(`/costs/expenses/${id}/submit/`),
    reconcile: (id: string) =>
      api.post<Expense>(`/costs/expenses/${id}/reconcile/`),
    delete: (id: string) =>
      api.del<void>(`/costs/expenses/${id}/`),
  },

  expenseCategories: {
    list: (params?: { page_size?: number; status?: string; search?: string }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<ExpenseCategory> | ExpenseCategory[]>(
        '/costs/expense-categories/',
        params,
        signal,
      ),
    create: (body: ExpenseCategoryRequest) =>
      api.post<ExpenseCategory>('/costs/expense-categories/', body),
    update: (id: string, body: Partial<ExpenseCategoryRequest>) =>
      api.patch<ExpenseCategory>(`/costs/expense-categories/${id}/`, body),
  },

  expensePolicies: {
    list: (params?: { expense_category?: string; page_size?: number }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<ExpensePolicy> | ExpensePolicy[]>(
        '/costs/expense-policies/',
        params,
        signal,
      ),
    create: (body: ExpensePolicyRequest) =>
      api.post<ExpensePolicy>('/costs/expense-policies/', body),
    update: (id: string, body: Partial<ExpensePolicyRequest>) =>
      api.patch<ExpensePolicy>(`/costs/expense-policies/${id}/`, body),
  },

  driverAdvances: {
    list: (params?: { driver?: string; trip?: string; status?: string; page?: number; page_size?: number }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<DriverAdvance> | DriverAdvance[]>(
        '/costs/advances/',
        params,
        signal,
      ),
    issue: (body: DriverAdvanceRequest) =>
      api.post<DriverAdvance>('/costs/advances/', body),
    settle: (id: string) =>
      api.post<DriverAdvance>(`/costs/advances/${id}/settle/`),
    balance: (id: string) =>
      api.get<{ advance_id: string; balance: string }>(`/costs/advances/${id}/balance/`),
  },

  get cashAdvances() {
    return this.driverAdvances;
  },

  incentives: {
    list: (params?: { driver?: string; trip?: string; status?: string; page?: number; page_size?: number }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<Incentive> | Incentive[]>(
        '/costs/incentives/',
        params,
        signal,
      ),
    create: (body: IncentiveRequest) =>
      api.post<Incentive>('/costs/incentives/', body),
    update: (id: string, body: Partial<IncentiveRequest>) =>
      api.patch<Incentive>(`/costs/incentives/${id}/`, body),
    submit: (id: string) =>
      api.post<Incentive>(`/costs/incentives/${id}/submit/`),
  },

  costAllocations: {
    list: (params?: { financial_period?: string; vehicle?: string; page_size?: number }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<CostAllocation> | CostAllocation[]>(
        '/costs/allocations/',
        params,
        signal,
      ),
    allocate: (body: CostAllocationRequest) =>
      api.post<{ message: string; count: number }>('/costs/allocations/', body),
  },

  costCentres: {
    list: (params?: { page_size?: number }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<CostCentre> | CostCentre[]>(
        '/platform/cost-centres/',
        params,
        signal,
      ),
  },

  financialPeriods: {
    list: (params?: { status?: string; page_size?: number }, signal?: AbortSignal) =>
      api.get<PaginatedResponse<FinancialPeriod> | FinancialPeriod[]>(
        '/platform/financial-periods/',
        params,
        signal,
      ),
  },
};
