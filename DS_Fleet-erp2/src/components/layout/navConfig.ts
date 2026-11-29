import {
  LayoutDashboard, ClipboardList, Briefcase, Send, Route, Truck, UserRound, Satellite,
  Wrench, Hammer, PackageSearch, Disc, Receipt, Fuel, CreditCard, FileText, TrendingUp,
  BarChart3, Activity, Bell, Users, Settings, History, Target, GitBranch, CalendarClock,
  CheckSquare, Building2, MapPin, Store, AlertTriangle, Calculator, BookOpen, FileCheck, Scale,
  Package, ScanLine, Bike, Wallet, Banknote, Search, UploadCloud, PackageCheck, FileSpreadsheet,
  type LucideIcon,
} from 'lucide-react';
import type { Permission } from '@/lib/auth';

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  badge?: number;
  /** When set, the item is hidden for anyone without this permission (see Sidebar.tsx). */
  permission?: Permission;
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const navSections: NavSection[] = [
  {
    label: 'Overview',
    items: [
      { label: 'Dashboard', to: '/app', icon: LayoutDashboard },
      { label: 'Approvals', to: '/app/approvals', icon: CheckSquare, permission: 'approvals:read' },
    ],
  },
  {
    label: 'Courier Operations',
    items: [
      { label: 'Parcel Booking', to: '/app/courier/parcels', icon: Package, permission: 'courier:book' },
      { label: 'Inbound Scan', to: '/app/courier/inbound', icon: ScanLine, permission: 'courier:scan' },
      { label: 'Bagging & Transit', to: '/app/courier/bagging', icon: PackageCheck, permission: 'courier:dispatch' },
      { label: 'Vehicle Manifests', to: '/app/courier/manifests', icon: FileSpreadsheet, permission: 'courier:dispatch' },
      { label: 'Rider Runsheets', to: '/app/courier/runsheets', icon: Bike, permission: 'courier:deliver' },
      { label: 'Courier Analytics', to: '/app/courier/analytics', icon: BarChart3, permission: 'analytics:read' },
      { label: 'Public Tracking', to: '/track', icon: Search },
    ],
  },
  {
    label: 'Merchant Portal',
    items: [
      { label: 'Merchant Dashboard', to: '/app/merchant', icon: Store, permission: 'merchant:portal' },
      { label: 'Bulk Order Upload', to: '/app/merchant/bulk-upload', icon: UploadCloud, permission: 'merchant:portal' },
      { label: 'COD Statement', to: '/app/merchant/cod', icon: Wallet, permission: 'merchant:portal' },
    ],
  },
  {
    label: 'COD & Settlements',
    items: [
      { label: 'Rider Cash Close', to: '/app/cod/cashier', icon: Banknote, permission: 'cod:collect' },
      { label: 'Merchant Payouts', to: '/app/cod/payouts', icon: Calculator, permission: 'cod:remit' },
    ],
  },
  {
    label: 'CRM',
    items: [
      { label: 'CRM Overview', to: '/app/crm', icon: Target, permission: 'crm:read' },
      { label: 'Leads', to: '/app/crm/leads', icon: Users, permission: 'crm:read' },
      { label: 'Pipeline', to: '/app/crm/pipeline', icon: GitBranch, permission: 'crm:read' },
      { label: 'Follow-ups', to: '/app/crm/followups', icon: CalendarClock, permission: 'crm:read' },
    ],
  },
  {
    label: 'Operations',
    items: [
      { label: 'Customers', to: '/app/customers', icon: Building2, permission: 'customers:read' },
      { label: 'RRR', to: '/app/rrr', icon: ClipboardList, permission: 'rrr:read' },
      { label: 'Jobs', to: '/app/jobs', icon: Briefcase, permission: 'jobs:read' },
      { label: 'Dispatch', to: '/app/dispatch', icon: Send, permission: 'dispatch:write' },
      { label: 'Trips', to: '/app/trips', icon: Route, permission: 'trips:read' },
      { label: 'Exceptions', to: '/app/exceptions', icon: AlertTriangle, permission: 'exceptions:read' },
      { label: 'Locations & Routes', to: '/app/locations', icon: MapPin, permission: 'locations:read' },
    ],
  },
  {
    label: 'Fleet',
    items: [
      { label: 'Vehicles', to: '/app/fleet/vehicles', icon: Truck, permission: 'fleet:read' },
      { label: 'Drivers', to: '/app/fleet/drivers', icon: UserRound, permission: 'drivers:read' },
      { label: 'Live Tracking', to: '/app/fleet/tracking', icon: Satellite, permission: 'tracking:read' },
    ],
  },
  {
    label: 'Maintenance',
    items: [
      { label: 'Workshops', to: '/app/maintenance/workshops', icon: Wrench, permission: 'maintenance:read' },
      { label: 'Maintenance', to: '/app/maintenance', icon: Hammer, permission: 'maintenance:read' },
      { label: 'Parts', to: '/app/maintenance/parts', icon: PackageSearch, permission: 'inventory:read' },
      { label: 'Tyres', to: '/app/maintenance/tyres', icon: Disc, permission: 'tyres:read' },
    ],
  },
  {
    label: 'Finance',
    items: [
      { label: 'Expenses', to: '/app/finance/expenses', icon: Receipt, permission: 'expenses:read' },
      { label: 'Fuel', to: '/app/finance/fuel', icon: Fuel, permission: 'fuel:read' },
      { label: 'Cost Allocation', to: '/app/finance/allocations', icon: Calculator, permission: 'costs:allocate' },
      { label: 'Billing', to: '/app/finance/billing', icon: CreditCard, permission: 'billing:read' },
      { label: 'Invoices', to: '/app/finance/invoices', icon: FileText, permission: 'billing:read' },
      { label: 'General Ledger', to: '/app/finance/general-ledger', icon: BookOpen, permission: 'finance:read' },
      { label: 'Journal Postings', to: '/app/finance/postings', icon: FileCheck, permission: 'finance:read' },
      { label: 'AR & AP Balances', to: '/app/finance/balances', icon: Scale, permission: 'finance:read' },
      { label: 'Vendors', to: '/app/vendors', icon: Store, permission: 'vendors:read' },
      { label: 'Vehicle P&L', to: '/app/finance/vehicle-pnl', icon: TrendingUp, permission: 'finance:read' },
    ],
  },
  {
    label: 'Monitoring',
    items: [
      { label: 'Daily Digest', to: '/app/monitoring/digest', icon: CalendarClock },
    ],
  },
  {
    label: 'Analytics',
    items: [
      { label: 'Reports', to: '/app/reports', icon: BarChart3, permission: 'analytics:read' },
      { label: 'Analytics', to: '/app/analytics', icon: Activity, permission: 'analytics:read' },
      { label: 'Alerts', to: '/app/alerts', icon: Bell },
    ],
  },
  {
    label: 'Administration',
    items: [
      { label: 'Users & Roles', to: '/app/admin/users', icon: Users, permission: 'users:read' },
      { label: 'Settings', to: '/app/admin/settings', icon: Settings, permission: 'platform:read' },
      { label: 'Audit Trail', to: '/app/admin/audit', icon: History, permission: 'audit:read' },
    ],
  },
];
