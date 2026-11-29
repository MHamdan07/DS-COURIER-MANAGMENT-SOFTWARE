import { config } from './config';
import { supabase } from './supabase';

/**
 * Typed API client for the Django REST backend.
 * - Injects Supabase access token in Authorization header.
 * - Normalizes Django {"error": {"code", "message", "details"}} into ApiError.
 * - On 401, attempts a single session refresh via Supabase and retries once, then signs out.
 */

export class ApiError extends Error {
  status: number;
  code: string;
  details?: Record<string, any>;

  constructor(status: number, message: string, code = 'ERROR', details?: Record<string, any>) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  retryOn401?: boolean;
  _isRetry?: boolean;
}


export function isAbortError(err: unknown, sig?: AbortSignal): boolean {
  if (sig?.aborted) return true;
  if (!err) return false;
  const e = err as any;
  if (e.name === 'AbortError' || e.name === 'CanceledError' || e.code === 20) return true;
  if (typeof e.message === 'string' && (e.message.includes('aborted') || e.message.includes('canceled') || e.message.includes('cancelled'))) {
    return true;
  }
  return false;
}

async function resolveAuthToken(signal?: AbortSignal): Promise<string | undefined> {
  if (signal?.aborted) return undefined;

  try {
    const { data } = await supabase.auth.getSession();
    if (data?.session?.access_token) {
      return data.session.access_token;
    }
  } catch {
    // continue
  }

  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        if (key && (key.startsWith('sb-') || key.includes('auth-token')) && key.endsWith('-auth-token')) {
          const raw = localStorage.getItem(key);
          if (raw) {
            const parsed = JSON.parse(raw);
            if (parsed?.access_token) {
              return parsed.access_token;
            }
          }
        }
      }
    }
  } catch {
    // continue
  }

  return new Promise<string | undefined>((resolve) => {
    let resolved = false;
    let sub: any = null;

    const timeout = setTimeout(() => {
      if (!resolved) {
        resolved = true;
        sub?.subscription?.unsubscribe();
        resolve(undefined);
      }
    }, 800);

    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!resolved && session?.access_token) {
        resolved = true;
        clearTimeout(timeout);
        data?.subscription?.unsubscribe();
        resolve(session.access_token);
      }
    });
    sub = data;

    if (signal) {
      signal.addEventListener('abort', () => {
        if (!resolved) {
          resolved = true;
          clearTimeout(timeout);
          sub?.subscription?.unsubscribe();
          resolve(undefined);
        }
      });
    }
  });
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    query,
    headers: customHeaders = {},
    signal,
    retryOn401 = true,
  } = options;

  // Build clean URL
  let basePath = path.startsWith('/') ? path : `/${path}`;
  if (config.apiBase.endsWith('/api/v1') && basePath.startsWith('/api/v1/')) {
    basePath = basePath.slice(7);
  }
  const fullUrl = path.startsWith('http://') || path.startsWith('https://')
    ? new URL(path)
    : new URL(`${config.apiBase}${basePath}`);

  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== '') {
        fullUrl.searchParams.set(k, String(v));
      }
    }
  }

  if (signal?.aborted) {
    const abortErr = new Error('Request was aborted');
    abortErr.name = 'AbortError';
    throw abortErr;
  }

  // Retrieve current Supabase access token (waiting if auth is restoring)
  const token = await resolveAuthToken(signal);

  const reqHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...customHeaders,
  };

  if (token) {
    reqHeaders.Authorization = `Bearer ${token}`;
  }

  if (body !== undefined && !(body instanceof FormData)) {
    reqHeaders['Content-Type'] = 'application/json';
  }

  const isGet = method.toUpperCase() === 'GET';
  const canRetry = isGet && !options._isRetry;

  let res: Response;
  try {
    res = await fetch(fullUrl.toString(), {
      method,
      headers: reqHeaders,
      body: body instanceof FormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (err) {
    if (isAbortError(err, signal)) {
      const abortErr = new Error('Request was aborted');
      abortErr.name = 'AbortError';
      throw abortErr;
    }
    // For GET requests only: retry once after 500 ms on real network failure
    if (canRetry) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      if (signal?.aborted) {
        const abortErr = new Error('Request was aborted');
        abortErr.name = 'AbortError';
        throw abortErr;
      }
      return await apiRequest<T>(path, { ...options, _isRetry: true });
    }
    throw new ApiError(0, 'Network error — check your connection and try again.', 'NETWORK_ERROR');
  }

  // For GET requests only: retry once after 500 ms on 502/503/504 Bad Gateway / Service Unavailable
  if ([502, 503, 504].includes(res.status) && canRetry) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    if (signal?.aborted) {
      const abortErr = new Error('Request was aborted');
      abortErr.name = 'AbortError';
      throw abortErr;
    }
    return await apiRequest<T>(path, { ...options, _isRetry: true });
  }

  // Handle 401 with session refresh & single retry
  if (res.status === 401 && retryOn401) {
    try {
      const { data: refreshData, error: refreshError } = await supabase.auth.refreshSession();
      if (!refreshError && refreshData.session?.access_token) {
        // Retry once with new token and retryOn401 = false
        return await apiRequest<T>(path, { ...options, retryOn401: false });
      }
    } catch {
      // Refresh failed
    }

    // Refresh was unsuccessful or retry also failed: sign out
    await supabase.auth.signOut().catch(() => {});
    throw new ApiError(401, 'Your session has expired. Please sign in again.', 'SESSION_EXPIRED');
  }

  const text = await res.text();
  const data = text ? safeParse(text) : null;

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let code = 'ERROR';
    let details: Record<string, any> | undefined;

    if (data && typeof data === 'object') {
      const errorObj = (data as { error?: { code?: string; message?: string; details?: unknown } }).error;
      if (errorObj && typeof errorObj === 'object') {
        code = errorObj.code || code;
        message = errorObj.message || message;
        if (errorObj.details && typeof errorObj.details === 'object' && !Array.isArray(errorObj.details)) {
          details = errorObj.details as Record<string, any>;
        } else if (typeof errorObj.details === 'string' && errorObj.details !== 'null' && errorObj.details.trim() !== '') {
          details = { detail: errorObj.details };
        }
      } else if ('detail' in data && typeof (data as { detail?: string }).detail === 'string') {
        message = (data as { detail: string }).detail;
      } else if ('non_field_errors' in data && Array.isArray((data as { non_field_errors?: unknown[] }).non_field_errors)) {
        const nf = (data as { non_field_errors: unknown[] }).non_field_errors;
        if (nf.length > 0) message = String(nf[0]);
      } else {
        const entries = Object.entries(data as Record<string, unknown>);
        if (entries.length > 0) {
          const [field, val] = entries[0];
          if (Array.isArray(val) && val.length > 0) {
            message = `${field}: ${String(val[0])}`;
          } else if (typeof val === 'string') {
            message = `${field}: ${val}`;
          }
        }
      }
    }

    if (res.status === 403) {
      code = 'PERMISSION_DENIED';
      message = "You don't have access to this area";
    }

    throw new ApiError(res.status, message, code, details);
  }

  return data as T;
}

function safeParse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

export const api = {
  get: <T>(path: string, query?: RequestOptions['query'], signal?: AbortSignal) =>
    apiRequest<T>(path, { method: 'GET', query, signal }),
  post: <T>(path: string, body?: unknown, signal?: AbortSignal, headers?: Record<string, string>) =>
    apiRequest<T>(path, { method: 'POST', body, signal, headers }),
  patch: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    apiRequest<T>(path, { method: 'PATCH', body, signal }),
  put: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    apiRequest<T>(path, { method: 'PUT', body, signal }),
  del: <T>(path: string, signal?: AbortSignal) =>
    apiRequest<T>(path, { method: 'DELETE', signal }),
};
