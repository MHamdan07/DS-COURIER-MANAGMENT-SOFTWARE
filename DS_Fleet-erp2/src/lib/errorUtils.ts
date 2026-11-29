import { ApiError } from './apiClient';

/**
 * Extracts field-level validation errors returned by Django REST backend.
 * Django returns errors in the shape {"error": {"code": "VALIDATION_ERROR", "message": "...", "details": { "field": ["error msg"] }}}.
 * apiClient normalizes this into ApiError with `details`.
 */
export function extractFieldErrors(err: unknown): Record<string, string> {
  if (!err) return {};
  if (err instanceof ApiError && err.details && typeof err.details === 'object') {
    const res: Record<string, string> = {};
    for (const [key, val] of Object.entries(err.details)) {
      if (val === null || val === undefined || val === 'null') continue;
      if (Array.isArray(val)) {
        const text = val.map((v) => (typeof v === 'string' ? v : JSON.stringify(v))).join(' ').trim();
        if (text) res[key] = text;
      } else if (typeof val === 'string' && val.trim() !== '') {
        res[key] = val;
      } else if (typeof val === 'number' || typeof val === 'boolean') {
        res[key] = String(val);
      }
    }
    return res;
  }
  return {};
}

export function getErrorMessage(err: unknown, fallback = 'An unexpected error occurred'): string {
  if (isAbortError(err)) return '';
  if (err instanceof ApiError) {
    const isGenericPermMsg =
      !err.message ||
      /^(permission denied|forbidden|you do not have permission)/i.test(err.message.trim());

    if (isPermissionError(err) && isGenericPermMsg) {
      return "You don't have access to this area";
    }

    if (err.details && typeof err.details === 'object') {
      const fieldEntries = Object.entries(err.details).filter(([k, v]) => {
        if (v === null || v === undefined) return false;
        const s = Array.isArray(v) ? v.join(', ') : String(v);
        if (!s || s === 'null' || s === 'undefined' || s.trim() === '') return false;
        if ((k === 'detail' || k === 'non_field_errors') && (s.trim() === err.message.trim() || s === 'null')) return false;
        return true;
      });
      if (fieldEntries.length > 0) {
        const msgs = fieldEntries.map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`);
        return `${err.message} (${msgs.join('; ')})`;
      }
    }
    return err.message || fallback;
  }

  if (isPermissionError(err)) {
    const msg = (err as any)?.message;
    if (msg && !/^(permission denied|forbidden|you do not have permission)/i.test(msg.trim())) {
      return msg;
    }
    return "You don't have access to this area";
  }

  if (err instanceof Error) return err.message;
  return fallback;
}

export function isPermissionError(err: unknown): boolean {
  if (!err) return false;
  if (err instanceof ApiError) {
    return err.status === 403 || err.code === 'PERMISSION_DENIED';
  }
  const status = (err as any)?.status;
  if (status === 403) return true;
  const msg = ((err as any)?.message || '').toLowerCase();
  return (
    msg.includes('permission') ||
    msg.includes('forbidden') ||
    msg.includes("don't have access") ||
    msg.includes('not have permission')
  );
}

export function isAbortError(err: unknown): boolean {
  if (!err) return false;
  if ((err as any)?.name === 'AbortError') return true;
  const msg = ((err as any)?.message || '').toLowerCase();
  return (
    msg.includes('aborted') ||
    msg.includes('aborterror') ||
    msg.includes('cancelled') ||
    msg.includes('canceled')
  );
}

