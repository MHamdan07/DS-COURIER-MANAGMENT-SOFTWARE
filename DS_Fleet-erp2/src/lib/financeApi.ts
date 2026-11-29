import { api } from './apiClient';
import type { components } from './api-types';

export type GLAccount = components['schemas']['GLAccount'];
export type GLAccountRequest = components['schemas']['GLAccountRequest'];
export type AccountTypeEnum = components['schemas']['AccountTypeEnum'];

export type PostingRule = components['schemas']['PostingRule'] & {
  expense_category_name?: string | null;
};
export type PostingRuleRequest = components['schemas']['PostingRuleRequest'];
export type PostingRuleEventTypeEnum = components['schemas']['PostingRuleEventTypeEnum'];

export type PostingLine = components['schemas']['FinancialPostingLine'] & {
  gl_account_name?: string | null;
};
export type Posting = Omit<components['schemas']['FinancialPosting'], 'lines'> & {
  financial_period_name?: string | null;
  source_document_number?: string | null;
  lines?: PostingLine[];
};
export type FinancialPostingStatusEnum = components['schemas']['FinancialPostingStatusEnum'];
export type FinancialPostingSourceTypeEnum = components['schemas']['FinancialPostingSourceTypeEnum'];

export type ARBalance = components['schemas']['ARBalance'] & {
  erp_open_invoices_total?: string;
  current_amount?: string;
  aging_1_30?: string;
  aging_31_60?: string;
  aging_61_90?: string;
  aging_90_plus?: string;
};
export type APBalance = components['schemas']['APBalance'];

export interface CustomerCreditPosition {
  customer_id: string;
  credit_limit: string;
  ar_balance: string;
  unposted_invoices: string;
  available: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const financeApi = {
  // Chart of Accounts
  glAccounts: {
    list: (params?: {
      search?: string;
      account_type?: string;
      status?: string;
      company?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<GLAccount>>('/finance/gl-accounts/', params),
    get: (id: string) => api.get<GLAccount>(`/finance/gl-accounts/${id}/`),
    create: (body: Partial<GLAccountRequest>) => api.post<GLAccount>('/finance/gl-accounts/', body),
    update: (id: string, body: Partial<GLAccountRequest>) =>
      api.patch<GLAccount>(`/finance/gl-accounts/${id}/`, body),
    delete: (id: string) => api.del(`/finance/gl-accounts/${id}/`),
  },

  // Posting Rules
  postingRules: {
    list: (params?: {
      event_type?: string;
      status?: string;
      company?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<PostingRule>>('/finance/posting-rules/', params),
    get: (id: string) => api.get<PostingRule>(`/finance/posting-rules/${id}/`),
    create: (body: Partial<PostingRuleRequest>) =>
      api.post<PostingRule>('/finance/posting-rules/', body),
    update: (id: string, body: Partial<PostingRuleRequest>) =>
      api.patch<PostingRule>(`/finance/posting-rules/${id}/`, body),
    delete: (id: string) => api.del(`/finance/posting-rules/${id}/`),
  },

  // Financial Postings
  postings: {
    list: (params?: {
      search?: string;
      status?: string;
      source_type?: string;
      date_from?: string;
      date_to?: string;
      company?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<Posting>>('/finance/postings/', params),
    get: (id: string) => api.get<Posting>(`/finance/postings/${id}/`),
    retry: (id: string) => api.post<Posting>(`/finance/postings/${id}/retry/`, {}),
  },

  // Posting Lines
  postingLines: {
    list: (params?: {
      financial_posting?: string;
      gl_account?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<PostingLine>>('/finance/posting-lines/', params),
    get: (id: string) => api.get<PostingLine>(`/finance/posting-lines/${id}/`),
  },

  // AR & AP Balances
  arBalances: {
    list: (params?: {
      customer?: string;
      search?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<ARBalance>>('/finance/ar-balances/', params),
    get: (id: string) => api.get<ARBalance>(`/finance/ar-balances/${id}/`),
  },

  apBalances: {
    list: (params?: {
      vendor?: string;
      search?: string;
      page?: number;
      page_size?: number;
    }) => api.get<PaginatedResponse<APBalance>>('/finance/ap-balances/', params),
    get: (id: string) => api.get<APBalance>(`/finance/ap-balances/${id}/`),
  },

  // Customer Credit Position
  creditPosition: {
    get: (customerId: string) =>
      api.get<CustomerCreditPosition>(`/finance/customer-credit-position/${customerId}/`),
  },
};
