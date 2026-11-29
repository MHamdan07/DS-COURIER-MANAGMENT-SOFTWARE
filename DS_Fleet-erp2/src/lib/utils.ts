import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export {
  formatCurrency,
  formatDate,
  formatDateTime,
  formatHeaderDateTime,
  toUTCFromCompanyTime,
  toCompanyDateTimeLocal,
  getCompanyDateTimeNow,
  getCompanyToday,
} from './format';

export {
  OPEN_TRIP_STATUSES,
  BUSY_DISPATCH_STATUSES,
  isOpenTrip,
  isBusyDispatch,
  getBusyResourceIds,
  isPrimeMoverAvailable,
  isTrailerAvailable,
  isDriverAvailable,
  getAvailableDispatchResources,
} from './dispatchAvailability';

export function formatNumber(value: number, decimals = 0) {
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

export function formatPercent(value: number, decimals = 1) {
  return `${value.toFixed(decimals)}%`;
}

export function timeAgo(date: string | Date) {
  const d = typeof date === 'string' ? new Date(date) : date;
  const seconds = Math.floor((Date.now() - d.getTime()) / 1000);
  const intervals: [number, string][] = [
    [31536000, 'y'],
    [2592000, 'mo'],
    [86400, 'd'],
    [3600, 'h'],
    [60, 'm'],
  ];
  for (const [secs, label] of intervals) {
    const count = Math.floor(seconds / secs);
    if (count >= 1) return `${count}${label} ago`;
  }
  return 'just now';
}

export function initials(name: string) {
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0])
    .join('')
    .toUpperCase();
}
