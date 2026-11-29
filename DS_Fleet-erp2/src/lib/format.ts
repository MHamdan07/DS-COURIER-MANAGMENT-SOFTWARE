import { getAppSettings } from './settings';

/**
 * Standard money formatter using backend settings (currency_code, e.g. PKR -> Rs).
 * Safely parses string numbers from Django API decimal fields.
 */
export function formatCurrency(
  value: number | string | null | undefined,
  opts: { compact?: boolean; decimals?: number } = {},
): string {
  const { currencyCode } = getAppSettings();
  const prefix = currencyCode === 'PKR' ? 'Rs' : currencyCode;

  if (value === null || value === undefined || value === '') {
    return `${prefix}\u00A00.00`;
  }

  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (isNaN(num)) {
    return `${prefix}\u00A00.00`;
  }

  try {
    if (currencyCode === 'PKR') {
      if (opts.compact) {
        const formattedNum = new Intl.NumberFormat('en-US', {
          notation: 'compact',
          maximumFractionDigits: opts.decimals ?? 1,
        }).format(num);
        return `Rs\u00A0${formattedNum}`;
      }
      const decimals = opts.decimals ?? 2;
      const formattedNum = new Intl.NumberFormat('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      }).format(num);
      return `Rs\u00A0${formattedNum}`;
    }

    if (opts.compact) {
      return new Intl.NumberFormat('en-u-nu-latn', {
        style: 'currency',
        currency: currencyCode,
        currencyDisplay: 'code',
        notation: 'compact',
        maximumFractionDigits: opts.decimals ?? 1,
      }).format(num);
    }

    const decimals = opts.decimals ?? 2;
    return new Intl.NumberFormat('en-u-nu-latn', {
      style: 'currency',
      currency: currencyCode,
      currencyDisplay: 'code',
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    }).format(num);
  } catch {
    const decimals = opts.decimals ?? 2;
    return `${prefix}\u00A0${num.toFixed(decimals)}`;
  }
}

/**
 * Helper to compute timezone offset in milliseconds for a specific UTC date in target timezone.
 */
function getTimezoneOffsetMs(date: Date, timeZone: string): number {
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });
  const parts = formatter.formatToParts(date);
  const partMap: Record<string, string> = {};
  for (const p of parts) partMap[p.type] = p.value;
  let hour = parseInt(partMap.hour, 10);
  if (hour === 24) hour = 0;
  const wallClockUtc = Date.UTC(
    parseInt(partMap.year, 10),
    parseInt(partMap.month, 10) - 1,
    parseInt(partMap.day, 10),
    hour,
    parseInt(partMap.minute, 10),
    parseInt(partMap.second, 10)
  );
  return wallClockUtc - date.getTime();
}

/**
 * Converts a company wall-clock string (e.g. from <input type="datetime-local" />, '2026-10-03T08:00')
 * into an exact UTC ISO 8601 string ('2026-10-03T04:00:00.000Z') using the company timezone.
 * Browser local timezone is completely bypassed.
 */
export function toUTCFromCompanyTime(
  datetimeLocalStr: string | null | undefined,
  targetTimezone?: string,
): string {
  if (!datetimeLocalStr) return '';
  const trimmed = datetimeLocalStr.trim();
  if (trimmed.includes('Z') || /[+-]\d{2}:\d{2}$/.test(trimmed)) {
    return new Date(trimmed).toISOString();
  }
  const match = trimmed.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2})(?::(\d{2}))?)?$/);
  if (!match) {
    const parsed = new Date(trimmed);
    return isNaN(parsed.getTime()) ? '' : parsed.toISOString();
  }

  const { timezone: defaultTimezone } = getAppSettings();
  const timeZone = targetTimezone || defaultTimezone || 'Asia/Karachi';

  const [, y, m, d, hr = '00', min = '00', sec = '00'] = match;
  const targetWallClockUtc = Date.UTC(
    parseInt(y, 10),
    parseInt(m, 10) - 1,
    parseInt(d, 10),
    parseInt(hr, 10),
    parseInt(min, 10),
    parseInt(sec, 10)
  );

  let utcTime = targetWallClockUtc;
  for (let i = 0; i < 2; i++) {
    const offset = getTimezoneOffsetMs(new Date(utcTime), timeZone);
    utcTime = targetWallClockUtc - offset;
  }
  return new Date(utcTime).toISOString();
}

/**
 * Converts a UTC datetime string or Date object into 'YYYY-MM-DDTHH:mm' in the company timezone
 * for binding to <input type="datetime-local" />.
 */
export function toCompanyDateTimeLocal(
  date: string | Date | null | undefined,
  targetTimezone?: string,
): string {
  if (!date) return '';
  const d = typeof date === 'string' ? new Date(date) : date;
  if (isNaN(d.getTime())) return '';

  const { timezone: defaultTimezone } = getAppSettings();
  const timeZone = targetTimezone || defaultTimezone || 'Asia/Karachi';

  try {
    const formatter = new Intl.DateTimeFormat('en-GB', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
    const parts = formatter.formatToParts(d);
    const m: Record<string, string> = {};
    for (const p of parts) m[p.type] = p.value;
    let hour = m.hour;
    if (hour === '24') hour = '00';
    return `${m.year}-${m.month}-${m.day}T${hour}:${m.minute}`;
  } catch {
    return '';
  }
}

/**
 * Returns the current time (plus optional addHours) in the company timezone as 'YYYY-MM-DDTHH:mm'.
 * If zeroMinutes is true (default for scheduling forms), minutes are zeroed (e.g. 10:00 instead of 10:16)
 * to avoid minute drift.
 */
export function getCompanyDateTimeNow(
  addHours: number = 0,
  targetTimezone?: string,
  zeroMinutes: boolean = true,
): string {
  const targetMs = Date.now() + addHours * 3600 * 1000;
  const local = toCompanyDateTimeLocal(new Date(targetMs), targetTimezone);
  if (zeroMinutes && local && local.length >= 16) {
    return local.slice(0, 14) + '00';
  }
  return local;
}

/**
 * Returns today's date in company timezone as 'YYYY-MM-DD'.
 */
export function getCompanyToday(targetTimezone?: string): string {
  const local = getCompanyDateTimeNow(0, targetTimezone);
  return local ? local.slice(0, 10) : new Date().toISOString().slice(0, 10);
}

/**
 * Standard date formatter using backend settings (timezone, date_format DD/MM/YYYY).
 * Pure date strings (YYYY-MM-DD) are NEVER shifted by timezone or given hours/minutes.
 */
export function formatDate(
  date: string | Date | null | undefined,
  style: 'short' | 'medium' | 'long' = 'medium',
): string {
  if (!date) return '—';

  // Handle pure YYYY-MM-DD strings directly without timezone conversion to prevent day shifting
  if (typeof date === 'string') {
    const dateOnlyMatch = date.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (dateOnlyMatch) {
      const [, y, m, d] = dateOnlyMatch;
      const monthIdx = parseInt(m, 10) - 1;
      if (style === 'short') {
        const shortMonths = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        return `${d} ${shortMonths[monthIdx] ?? m} ${y}`;
      }
      if (style === 'long') {
        const longMonths = [
          'January', 'February', 'March', 'April', 'May', 'June',
          'July', 'August', 'September', 'October', 'November', 'December',
        ];
        return `${d} ${longMonths[monthIdx] ?? m} ${y}`;
      }
      return `${d}/${m}/${y}`;
    }
  }

  const d = typeof date === 'string' ? new Date(date) : date;
  if (isNaN(d.getTime())) return '—';

  const { timezone } = getAppSettings();

  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone: timezone,
      day: '2-digit',
      month: style === 'short' ? 'short' : style === 'long' ? 'long' : '2-digit',
      year: 'numeric',
    }).format(d);
  } catch {
    return d.toLocaleDateString();
  }
}

/**
 * Standard date+time formatter in the configured timezone (Asia/Dubai, DD/MM/YYYY 12h/24h).
 */
export function formatDateTime(date: string | Date | null | undefined): string {
  if (!date) return '—';
  const d = typeof date === 'string' ? new Date(date) : date;
  if (isNaN(d.getTime())) return '—';

  const { timezone, dateFormat, timeFormat } = getAppSettings();
  const is12h = timeFormat !== '24h';

  try {
    const dPart = new Intl.DateTimeFormat('en-GB', {
      timeZone: timezone,
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    }).format(d);

    const tPart = new Intl.DateTimeFormat('en-US', {
      timeZone: timezone,
      hour: '2-digit',
      minute: '2-digit',
      hour12: is12h,
    }).format(d);

    let formattedDate = dPart;
    if (dateFormat === 'YYYY-MM-DD') {
      const [day, month, year] = dPart.split('/');
      formattedDate = `${year}-${month}-${day}`;
    } else if (dateFormat === 'MM/DD/YYYY') {
      const [day, month, year] = dPart.split('/');
      formattedDate = `${month}/${day}/${year}`;
    }

    return `${formattedDate} ${tPart}`;
  } catch {
    return d.toLocaleString();
  }
}

/**
 * Formats date and time specifically for the app Header bar using configured timezone.
 */
export function formatHeaderDateTime(now: Date): { dateStr: string; timeStr: string } {
  const { timezone } = getAppSettings();

  try {
    const dateStr = new Intl.DateTimeFormat('en-GB', {
      timeZone: timezone,
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    }).format(now);

    const timeStr = new Intl.DateTimeFormat('en-US', {
      timeZone: timezone,
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(now);

    return { dateStr, timeStr };
  } catch {
    const d = String(now.getDate()).padStart(2, '0');
    const m = String(now.getMonth() + 1).padStart(2, '0');
    const y = now.getFullYear();
    return {
      dateStr: `${d}/${m}/${y}`,
      timeStr: now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };
  }
}

/**
 * Unified label format for financial periods across all dropdowns.
 * Format: "Oct 2026 – FY2026 P10"
 * Avoids any "undefined (open)" or "undefined".
 */
export function formatPeriodLabel(period?: {
  id?: string;
  name?: string | null;
  period_name?: string | null;
  period_no?: number | string | null;
  fiscal_year?: number | string | null;
  start_date?: string | null;
  end_date?: string | null;
  status?: string | null;
  is_closed?: boolean | null;
} | null): string {
  if (!period) return '—';

  if (period.name && typeof period.name === 'string' && !period.name.includes('undefined')) {
    return period.name;
  }
  if (period.period_name && typeof period.period_name === 'string' && !period.period_name.includes('undefined')) {
    return period.period_name;
  }
  if (period.start_date) {
    const d = new Date(period.start_date);
    if (!isNaN(d.getTime())) {
      const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      const monthStr = `${monthNames[d.getMonth()]} ${d.getFullYear()}`;
      const year = period.fiscal_year || d.getFullYear();
      const pNo = period.period_no || (d.getMonth() + 1);
      return `${monthStr} – FY${year} P${pNo}`;
    }
  }
  if (period.period_no) {
    const year = period.fiscal_year ? `FY${period.fiscal_year} ` : '';
    return `${year}P${period.period_no}`;
  }
  return 'Period';
}


