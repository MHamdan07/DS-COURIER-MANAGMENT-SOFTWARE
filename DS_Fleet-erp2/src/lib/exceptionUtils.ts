import type { BadgeTone } from '@/components/ui/Badge';

export interface ExceptionConfig {
  label: string;
  tone: BadgeTone;
  description: string;
}

export const EXCEPTION_CONFIG: Record<string, ExceptionConfig> = {
  // Fuel Anomalies
  fuel_odometer_regression: {
    label: 'Odometer Regression',
    tone: 'danger',
    description: 'Reported odometer is lower than the previous odometer reading for this vehicle.',
  },
  fuel_efficiency_deviation: {
    label: 'Efficiency Deviation',
    tone: 'warning',
    description: 'Calculated km/L deviates significantly from expected vehicle efficiency.',
  },
  fuel_duplicate: {
    label: 'Duplicate Fuel Log',
    tone: 'danger',
    description: 'Potential duplicate fuel entry with identical timestamp, vehicle, and volume.',
  },
  fuel_sensor_mismatch: {
    label: 'Sensor Mismatch',
    tone: 'warning',
    description: 'Refuel volume differs notably from fuel sensor telemetry telemetry delta.',
  },
  fuel_drain: {
    label: 'Fuel Drain Detected',
    tone: 'danger',
    description: 'Rapid drop in fuel level detected while vehicle engine was off.',
  },
  fuel_anomaly: {
    label: 'Fuel Anomaly',
    tone: 'warning',
    description: 'Unusual fuel consumption or fill-up reading flagged for audit.',
  },

  // Expense Control Flags
  expense_above_limit: {
    label: 'Above Policy Limit',
    tone: 'warning',
    description: 'Expense amount exceeds the maximum ceiling defined by company policy.',
  },
  expense_missing_receipt: {
    label: 'Missing Receipt',
    tone: 'danger',
    description: 'Category requires a verified receipt document, but none was provided.',
  },
  expense_duplicate_receipt: {
    label: 'Duplicate Receipt',
    tone: 'danger',
    description: 'Receipt voucher number has already been claimed on another expense.',
  },
  expense_unusual_amount: {
    label: 'Unusual Amount',
    tone: 'warning',
    description: 'Amount exceeds the unusual transaction threshold configured for this category.',
  },
  expense_unapproved_category: {
    label: 'Unapproved Category',
    tone: 'warning',
    description: 'Category is marked as non-standard or pending operational approval.',
  },
  expense_closed_trip: {
    label: 'Closed Trip Expense',
    tone: 'warning',
    description: 'Expense was recorded against a return-closed or verified trip.',
  },
  expense_unavailable_vehicle: {
    label: 'Unavailable Vehicle',
    tone: 'danger',
    description: 'Assigned vehicle was inactive, grounded, or decommissioned at expense date.',
  },
  expense_control: {
    label: 'Expense Control Flag',
    tone: 'warning',
    description: 'Expense flagged by automated compliance control checks.',
  },

  // Governance & Approvals
  no_approval_rule: {
    label: 'No Approval Rule',
    tone: 'warning',
    description: 'Document auto-approved because no active approval rule matched.',
  },

  // Operational Exceptions
  delay: {
    label: 'Trip Delay',
    tone: 'warning',
    description: 'Trip milestones exceeded estimated transit duration.',
  },
  missing_information: {
    label: 'Missing Information',
    tone: 'warning',
    description: 'Required odometer readings, timestamps, or documents are missing.',
  },
  missing_rate: {
    label: 'Missing Rate',
    tone: 'warning',
    description: 'Contract rate card line could not be resolved for billing.',
  },
  km_mismatch: {
    label: 'KM Mismatch',
    tone: 'warning',
    description: 'Trip logged distance differs substantially from GPS tracked route distance.',
  },

  // Tracking Exceptions
  stationary_after_start: {
    label: 'Stationary After Start',
    tone: 'warning',
    description: 'Vehicle has not moved for an extended period after trip start.',
  },
  route_deviation: {
    label: 'Route Deviation',
    tone: 'warning',
    description: 'Vehicle GPS path deviates from approved corridor.',
  },
  not_at_pickup: {
    label: 'Not At Pickup',
    tone: 'warning',
    description: 'Vehicle arrived at a geofence other than designated pickup location.',
  },
  excessive_idling: {
    label: 'Excessive Idling',
    tone: 'warning',
    description: 'Engine idling continuously beyond permissible thresholds.',
  },
  tracker_offline: {
    label: 'Tracker Offline',
    tone: 'danger',
    description: 'No telemetry signal received from tracker hardware.',
  },
  no_movement: {
    label: 'No Movement',
    tone: 'warning',
    description: 'Active dispatched vehicle has logged zero GPS movement.',
  },
};

/**
 * Returns badge label, tone, and description for any backend exception_type.
 * If unknown, falls back to a clean humanized label and neutral tone.
 */
export function getExceptionBadgeProps(exceptionType: string): ExceptionConfig {
  const match = EXCEPTION_CONFIG[exceptionType];
  if (match) return match;

  // Clean fallback for any unlisted or custom exception type
  const cleanLabel = exceptionType
    .replace(/^(fuel_|expense_)/, '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());

  return {
    label: cleanLabel || 'Anomaly',
    tone: 'warning',
    description: `Flagged exception: ${exceptionType}`,
  };
}


export function isExceptionCoveredByControlFlags(
  exceptionType: string,
  controlFlags: string[] = []
): boolean {
  if (!controlFlags || controlFlags.length === 0) return false;
  const flagsLower = controlFlags.map((f) => f.toLowerCase());

  switch (exceptionType) {
    case 'no_approval_rule':
      return flagsLower.some(
        (f) => f.includes('no approval rule') || f.includes('auto-approved')
      );
    case 'fuel_duplicate':
      return flagsLower.some((f) => f.includes('duplicate'));
    case 'fuel_odometer_regression':
      return flagsLower.some((f) => f.includes('odometer'));
    case 'fuel_efficiency_deviation':
      return flagsLower.some((f) => f.includes('efficiency'));
    case 'fuel_sensor_mismatch':
      return flagsLower.some((f) => f.includes('sensor'));
    case 'fuel_drain':
      return flagsLower.some((f) => f.includes('drain'));
    case 'expense_duplicate_receipt':
      return flagsLower.some((f) => f.includes('duplicate'));
    case 'expense_missing_receipt':
      return flagsLower.some((f) => f.includes('missing receipt') || f.includes('receipt'));
    case 'expense_above_limit':
      return flagsLower.some((f) => f.includes('limit') || f.includes('ceiling'));
    case 'expense_unusual_amount':
      return flagsLower.some((f) => f.includes('unusual'));
    case 'expense_unapproved_category':
      return flagsLower.some((f) => f.includes('unapproved category') || f.includes('category'));
    case 'expense_closed_trip':
      return flagsLower.some((f) => f.includes('closed trip'));
    case 'expense_unavailable_vehicle':
      return flagsLower.some((f) => f.includes('unavailable vehicle'));
    default:
      return false;
  }
}


export const SOURCE_MODULE_LABELS: Record<string, string> = {
  operations: 'Operations',
  tracking: 'Tracking',
  fuel: 'Fuel',
  expense: 'Expense',
  billing: 'Billing',
  maintenance: 'Maintenance',
  incentive: 'Incentive',
  crm: 'CRM',
};

export function formatSourceModule(mod?: string | null): string {
  if (!mod) return '';
  const lower = mod.toLowerCase();
  return SOURCE_MODULE_LABELS[lower] || (mod.charAt(0).toUpperCase() + mod.slice(1).toLowerCase());
}
