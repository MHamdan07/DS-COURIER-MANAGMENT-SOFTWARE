import { api } from './apiClient';
import type { components } from './api-types';

export type Invoice = Omit<components['schemas']['Invoice'], 'lines'> & {
  customer_po_reference?: string | null;
  has_custom_payment_terms?: boolean;
  lines?: InvoiceLine[];
  posting_status?: string | null;
  posting_error?: string | null;
  posting_id?: string | null;
  control_flags?: string[];
};
export type InvoiceLine = components['schemas']['InvoiceLine'] & {
  job_no?: string | null;
  trip_no?: string | null;
  job_po_reference?: string | null;
  other_charge_label?: string | null;
  tax_rate?: string | number | null;
  tax_code_name?: string | null;
  tax_code_code?: string | null;
};
export type CreditDebitNote = components['schemas']['CreditDebitNote'];
export type BillingBasis = components['schemas']['BillingBasisEnum'];
export type ChargeType = components['schemas']['ChargeTypeEnum'];
export type NoteType = components['schemas']['NoteTypeEnum'];

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface CreateBlankInvoicePayload {
  customer_id: string;
  branch_id: string;
  billing_basis: BillingBasis;
  invoice_date?: string | null;
  currency_id?: string | null;
  contract_id?: string | null;
  period_from?: string | null;
  period_to?: string | null;
}

export interface CreateInvoiceFromJobsPayload {
  customer_id: string;
  job_ids: string[];
  invoice_date?: string | null;
  billing_basis?: 'job' | 'trip';
}

export interface CreateMonthlyInvoicesPayload {
  company_id: string;
  period_from: string;
  period_to: string;
  invoice_date?: string | null;
}

export interface CreateRentalInvoicePayload {
  contract_id: string;
  period_from: string;
  period_to: string;
  invoice_date?: string | null;
  branch_id?: string | null;
}

export interface AddInvoiceLinePayload {
  description: string;
  quantity: string | number;
  rate: string | number;
  charge_type?: ChargeType;
  other_charge_label?: string | null;
  tax_code_id?: string | null;
  discount_amount?: string | number;
  job_id?: string | null;
  trip_id?: string | null;
  job_charge_id?: string | null;
  rate_card_line_id?: string | null;
}

export interface SetLineDiscountPayload {
  line_id?: string;
  discount_amount: string | number;
}

export interface CreateNotePayload {
  invoice_id: string;
  note_type: NoteType;
  amount: string | number;
  reason: string;
  tax_amount?: string | number | null;
}

export const billingApi = {
  invoices: {
    list: (
      params?: {
        page?: number;
        page_size?: number;
        search?: string;
        customer?: string;
        status?: string;
        branch?: string;
        period_from?: string;
        period_to?: string;
      },
      signal?: AbortSignal,
    ) =>
      api.get<PaginatedResponse<Invoice> | Invoice[]>(
        '/billing/invoices/',
        params,
        signal,
      ),

    get: (id: string, signal?: AbortSignal) =>
      api.get<Invoice>(`/billing/invoices/${id}/`, undefined, signal),

    createBlank: (body: CreateBlankInvoicePayload, headers?: Record<string, string>) =>
      api.post<Invoice>('/billing/invoices/blank/', body, undefined, headers),

    createFromJobs: (body: CreateInvoiceFromJobsPayload, headers?: Record<string, string>) =>
      api.post<Invoice>('/billing/invoices/from-jobs/', body, undefined, headers),

    createMonthly: (body: CreateMonthlyInvoicesPayload, headers?: Record<string, string>) =>
      api.post<Invoice[]>('/billing/invoices/monthly/', body, undefined, headers),

    createRental: (body: CreateRentalInvoicePayload, headers?: Record<string, string>) =>
      api.post<Invoice>('/billing/invoices/rental/', body, undefined, headers),

    addLine: (invoiceId: string, body: AddInvoiceLinePayload) =>
      api.post<InvoiceLine>(`/billing/invoices/${invoiceId}/add-line/`, body),

    setDiscount: (invoiceId: string, body: SetLineDiscountPayload) =>
      api.post<InvoiceLine>(`/billing/invoices/${invoiceId}/set-discount/`, body),

    submit: (invoiceId: string) =>
      api.post<Invoice>(`/billing/invoices/${invoiceId}/submit/`),

    cancel: (invoiceId: string) =>
      api.post<Invoice>(`/billing/invoices/${invoiceId}/cancel/`),

    balance: (invoiceId: string) =>
      api.get<{ invoice_id: string; balance: string }>(
        `/billing/invoices/${invoiceId}/balance/`,
      ),

    update: (id: string, body: Partial<{ customer_po_reference: string | null }>) =>
      api.patch<Invoice>(`/billing/invoices/${id}/`, body),
  },

  notes: {
    list: (
      params?: {
        page?: number;
        page_size?: number;
        invoice?: string;
        customer?: string;
        note_type?: string;
        status?: string;
      },
      signal?: AbortSignal,
    ) =>
      api.get<PaginatedResponse<CreditDebitNote> | CreditDebitNote[]>(
        '/billing/notes/',
        params,
        signal,
      ),

    create: (body: CreateNotePayload) =>
      api.post<CreditDebitNote>('/billing/notes/', body),

    submit: (id: string) =>
      api.post<CreditDebitNote>(`/billing/notes/${id}/submit/`),

    cancel: (id: string) =>
      api.post<CreditDebitNote>(`/billing/notes/${id}/cancel/`),
  },
};
