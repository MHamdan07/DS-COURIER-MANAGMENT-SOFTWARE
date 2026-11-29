/**
 * Canonical Permission Registry for Momentum ERP (Frontend).
 * Kept strictly synchronized with backend/apps/platform/permissions_registry.py.
 */

export interface PermissionDefinition {
  code: string;
  module: string;
  action: string;
  description?: string;
}

export const ALL_SYSTEM_PERMISSIONS: PermissionDefinition[] = [
  // platform
  { code: 'platform:read', module: 'platform', action: 'read' },
  { code: 'platform:write', module: 'platform', action: 'write' },
  { code: 'users:read', module: 'users', action: 'read' },
  { code: 'users:write', module: 'users', action: 'write' },
  { code: 'audit:read', module: 'audit', action: 'read' },
  { code: 'approvals:read', module: 'approvals', action: 'read' },
  { code: 'approvals:write', module: 'approvals', action: 'write' },
  { code: 'approvals:self_override', module: 'approvals', action: 'self_override', description: 'Approve own requests (with mandatory reason)' },
  { code: 'integrations:read', module: 'integrations', action: 'read' },
  { code: 'integrations:write', module: 'integrations', action: 'write' },

  // masterdata
  { code: 'customers:read', module: 'customers', action: 'read' },
  { code: 'customers:write', module: 'customers', action: 'write' },
  { code: 'customers:create', module: 'customers', action: 'create', description: 'Create new customers' },
  { code: 'customers:finance_fields', module: 'customers', action: 'finance_fields', description: 'Edit credit limit, NTN/STRN, tax code, payment terms' },
  { code: 'vendors:read', module: 'vendors', action: 'read' },
  { code: 'vendors:write', module: 'vendors', action: 'write' },
  { code: 'fleet:read', module: 'fleet', action: 'read' },
  { code: 'fleet:write', module: 'fleet', action: 'write' },
  { code: 'drivers:read', module: 'drivers', action: 'read', description: 'View driver roster, licenses, and assignments' },
  { code: 'drivers:write', module: 'drivers', action: 'write', description: 'Create, update, assign drivers and manage licenses' },
  { code: 'vehicles:update_odometer', module: 'vehicles', action: 'update_odometer', description: 'Update vehicle odometer via dedicated action' },
  { code: 'locations:read', module: 'locations', action: 'read' },
  { code: 'locations:write', module: 'locations', action: 'write' },
  { code: 'documents:read', module: 'documents', action: 'read' },
  { code: 'documents:write', module: 'documents', action: 'write' },

  // operations
  { code: 'rrr:read', module: 'rrr', action: 'read' },
  { code: 'rrr:write', module: 'rrr', action: 'write' },
  { code: 'jobs:read', module: 'jobs', action: 'read' },
  { code: 'jobs:write', module: 'jobs', action: 'write' },
  { code: 'dispatch:write', module: 'dispatch', action: 'write' },
  { code: 'trips:read', module: 'trips', action: 'read' },
  { code: 'trips:write', module: 'trips', action: 'write' },
  { code: 'trips:verify', module: 'trips', action: 'verify' },
  { code: 'trips:override', module: 'trips', action: 'override' },
  { code: 'exceptions:read', module: 'exceptions', action: 'read' },
  { code: 'exceptions:write', module: 'exceptions', action: 'write' },

  // tracking
  { code: 'tracking:read', module: 'tracking', action: 'read' },
  { code: 'tracking:write', module: 'tracking', action: 'write' },

  // maintenance
  { code: 'maintenance:read', module: 'maintenance', action: 'read' },
  { code: 'maintenance:write', module: 'maintenance', action: 'write' },
  { code: 'inventory:read', module: 'inventory', action: 'read' },
  { code: 'inventory:write', module: 'inventory', action: 'write' },
  { code: 'inventory:adjust', module: 'inventory', action: 'adjust' },
  { code: 'parts:issue', module: 'parts', action: 'issue', description: 'Issue parts from store' },
  { code: 'tyres:read', module: 'tyres', action: 'read' },
  { code: 'tyres:write', module: 'tyres', action: 'write' },
  { code: 'tyres:manage', module: 'tyres', action: 'manage', description: 'Full tyre lifecycle management' },
  { code: 'assets:read', module: 'assets', action: 'read' },
  { code: 'assets:write', module: 'assets', action: 'write' },

  // costs
  { code: 'fuel:read', module: 'fuel', action: 'read' },
  { code: 'fuel:write', module: 'fuel', action: 'write' },
  { code: 'fuel:create', module: 'fuel', action: 'create', description: 'Log fuel transactions' },
  { code: 'expenses:read', module: 'expenses', action: 'read' },
  { code: 'expenses:write', module: 'expenses', action: 'write' },
  { code: 'expenses:reconcile', module: 'expenses', action: 'reconcile' },
  { code: 'trip_expenses:create', module: 'trip_expenses', action: 'create', description: 'Add expenses from trip sheet' },
  { code: 'advances:write', module: 'advances', action: 'write' },
  { code: 'advances:issue', module: 'advances', action: 'issue', description: 'Issue advance to driver' },
  { code: 'incentives:write', module: 'incentives', action: 'write' },
  { code: 'cost_allocation:execute', module: 'cost_allocation', action: 'execute' },
  { code: 'costs:allocate', module: 'costs', action: 'allocate' },

  // billing
  { code: 'billing:read', module: 'billing', action: 'read' },
  { code: 'billing:write', module: 'billing', action: 'write' },
  { code: 'rates:read', module: 'rates', action: 'read' },
  { code: 'rates:write', module: 'rates', action: 'write' },
  { code: 'contracts:read', module: 'contracts', action: 'read' },
  { code: 'contracts:write', module: 'contracts', action: 'write' },
  { code: 'contracts:create', module: 'contracts', action: 'create', description: 'Create new contracts' },
  { code: 'ratecards:create', module: 'ratecards', action: 'create', description: 'Create rate card drafts and lines' },
  { code: 'ratecards:activate', module: 'ratecards', action: 'activate', description: 'Activate rate cards' },
  { code: 'notes:write', module: 'notes', action: 'write' },
  { code: 'tax:manage', module: 'tax', action: 'manage', description: 'Create, edit, and inactivate sales tax codes' },

  // finance
  { code: 'finance:read', module: 'finance', action: 'read' },
  { code: 'finance:write', module: 'finance', action: 'write' },
  { code: 'finance:configure', module: 'finance', action: 'configure' },
  { code: 'finance:post', module: 'finance', action: 'post' },
  { code: 'finance:close_period', module: 'finance', action: 'close_period' },

  // analytics
  { code: 'analytics:read', module: 'analytics', action: 'read' },
  { code: 'analytics:executive', module: 'analytics', action: 'executive' },
  { code: 'analytics:configure', module: 'analytics', action: 'configure' },
  { code: 'reports:read', module: 'reports', action: 'read' },
  { code: 'reports:export', module: 'reports', action: 'export' },
  { code: 'dashboards:read', module: 'dashboards', action: 'read' },
  { code: 'dashboards:customize', module: 'dashboards', action: 'customize' },

  // crm (super_admin only)
  { code: 'crm:read', module: 'crm', action: 'read' },
  { code: 'crm:write', module: 'crm', action: 'write' },
  { code: 'leads:create', module: 'leads', action: 'create' },
  { code: 'leads:edit', module: 'leads', action: 'edit' },
  { code: 'leads:assign', module: 'leads', action: 'assign' },
  { code: 'followups:manage', module: 'followups', action: 'manage' },
];
