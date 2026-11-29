import { useState, useEffect } from 'react';
import {
  Building2,
  Calendar,
  Coins,
  FileDigit,
  GitBranch,
  Landmark,
  Settings2,
  Sliders,
  Truck,
  Satellite,
  MapPin,
  FileCheck,
  Tag,
  ShieldAlert,
  ShieldCheck,
  Wrench,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import { VehicleTypesTab } from './components/VehicleTypesTab';
import { TrackerDevicesTab } from './components/TrackerDevicesTab';
import { CitiesTab } from './components/CitiesTab';
import { DocumentTypesTab } from './components/DocumentTypesTab';
import { ServiceCategoriesTab } from './components/ServiceCategoriesTab';
import { ExpenseCategoriesTab } from './components/ExpenseCategoriesTab';
import { ExpensePoliciesTab } from './components/ExpensePoliciesTab';
import { CompanyProfileTab } from './components/CompanyProfileTab';
import { BranchesTab } from './components/BranchesTab';
import { DepartmentsTab } from './components/DepartmentsTab';
import { CostCentresTab } from './components/CostCentresTab';
import { FinancialPeriodsTab } from './components/FinancialPeriodsTab';
import { NumberSequencesTab } from './components/NumberSequencesTab';
import { TaxCodesTab } from './components/TaxCodesTab';
import { ApprovalRulesTab } from './components/ApprovalRulesTab';
import { SystemParametersTab } from './components/SystemParametersTab';

const SYSTEM_SECTIONS = [
  { id: 'company', label: 'Company Profile', icon: Building2 },
  { id: 'branches', label: 'Branches', icon: GitBranch },
  { id: 'departments', label: 'Departments', icon: Sliders },
  { id: 'cost-centres', label: 'Cost Centres', icon: Landmark },
  { id: 'financial', label: 'Financial Periods', icon: Calendar },
  { id: 'numbering', label: 'Document Numbering', icon: FileDigit },
  { id: 'tax-codes', label: 'Sales Tax Codes', icon: Coins },
  { id: 'approval-rules', label: 'Approval Rules', icon: ShieldCheck },
  { id: 'system', label: 'System Parameters', icon: Settings2 },
];

const MASTERDATA_SECTIONS = [
  { id: 'vehicle-types', label: 'Vehicle Types', icon: Truck },
  { id: 'tracker-devices', label: 'Tracker Devices', icon: Satellite },
  { id: 'cities', label: 'Cities', icon: MapPin },
  { id: 'document-types', label: 'Document Types', icon: FileCheck },
  { id: 'service-categories', label: 'Service Categories', icon: Wrench },
];

const FINANCE_SECTIONS = [
  { id: 'expense-categories', label: 'Expense Categories', icon: Tag },
  { id: 'expense-policies', label: 'Expense Policies', icon: ShieldAlert },
];

export function SettingsPage() {
  const [section, setSection] = useState('company');
  const [visitedSections, setVisitedSections] = useState<Set<string>>(() => new Set(['company']));
  useEffect(() => {
    setVisitedSections((prev) => (prev.has(section) ? prev : new Set(prev).add(section)));
  }, [section]);
  const { can } = useAuth();

  return (
    <div>
      <PageHeader
        title="Settings & Administration"
        description="Organization, financial periods, numbering, approval workflows, and master data reference configuration."
        breadcrumbs={[{ label: 'Administration' }, { label: 'Settings' }]}
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-4">
        <div className="lg:col-span-1">
          <Card className="space-y-4 p-2">
            <div>
              <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                System & Governance
              </p>
              <div className="space-y-0.5">
                {SYSTEM_SECTIONS.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => setSection(s.id)}
                    className={cn(
                      'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium transition-colors',
                      section === s.id
                        ? 'bg-brand-50 text-brand-800 font-semibold'
                        : 'text-slate-600 hover:bg-slate-50',
                    )}
                  >
                    <s.icon size={15} />
                    {s.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="border-t border-slate-100 pt-3">
              <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Master Data References
              </p>
              <div className="space-y-0.5">
                {MASTERDATA_SECTIONS.map((s) => (
                  <button
                    key={s.id}
                    onClick={() => setSection(s.id)}
                    className={cn(
                      'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium transition-colors',
                      section === s.id
                        ? 'bg-brand-50 text-brand-800 font-semibold'
                        : 'text-slate-600 hover:bg-slate-50',
                    )}
                  >
                    <s.icon size={15} />
                    {s.label}
                  </button>
                ))}
              </div>
            </div>

            {can('expenses:read') && (
              <div className="border-t border-slate-100 pt-3">
                <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Finance Reference
                </p>
                <div className="space-y-0.5">
                  {FINANCE_SECTIONS.map((s) => (
                    <button
                      key={s.id}
                      onClick={() => setSection(s.id)}
                      className={cn(
                        'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium transition-colors',
                        section === s.id
                          ? 'bg-brand-50 text-brand-800 font-semibold'
                          : 'text-slate-600 hover:bg-slate-50',
                      )}
                    >
                      <s.icon size={15} />
                      {s.label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </Card>
        </div>

        <div className="lg:col-span-3 min-w-0">
          <Card className="p-5 overflow-x-auto">
            {visitedSections.has('company') && <div className={section === 'company' ? undefined : 'hidden'}><CompanyProfileTab /></div>}
            {visitedSections.has('branches') && <div className={section === 'branches' ? undefined : 'hidden'}><BranchesTab /></div>}
            {visitedSections.has('departments') && <div className={section === 'departments' ? undefined : 'hidden'}><DepartmentsTab /></div>}
            {visitedSections.has('cost-centres') && <div className={section === 'cost-centres' ? undefined : 'hidden'}><CostCentresTab /></div>}
            {visitedSections.has('financial') && <div className={section === 'financial' ? undefined : 'hidden'}><FinancialPeriodsTab /></div>}
            {visitedSections.has('numbering') && <div className={section === 'numbering' ? undefined : 'hidden'}><NumberSequencesTab /></div>}
            {visitedSections.has('tax-codes') && <div className={section === 'tax-codes' ? undefined : 'hidden'}><TaxCodesTab /></div>}
            {visitedSections.has('approval-rules') && <div className={section === 'approval-rules' ? undefined : 'hidden'}><ApprovalRulesTab /></div>}
            {visitedSections.has('system') && <div className={section === 'system' ? undefined : 'hidden'}><SystemParametersTab /></div>}

            {visitedSections.has('vehicle-types') && <div className={section === 'vehicle-types' ? undefined : 'hidden'}><VehicleTypesTab /></div>}
            {visitedSections.has('tracker-devices') && <div className={section === 'tracker-devices' ? undefined : 'hidden'}><TrackerDevicesTab /></div>}
            {visitedSections.has('cities') && <div className={section === 'cities' ? undefined : 'hidden'}><CitiesTab /></div>}
            {visitedSections.has('document-types') && <div className={section === 'document-types' ? undefined : 'hidden'}><DocumentTypesTab /></div>}
            {visitedSections.has('service-categories') && <div className={section === 'service-categories' ? undefined : 'hidden'}><ServiceCategoriesTab /></div>}
            {visitedSections.has('expense-categories') && <div className={section === 'expense-categories' ? undefined : 'hidden'}><ExpenseCategoriesTab /></div>}
            {visitedSections.has('expense-policies') && <div className={section === 'expense-policies' ? undefined : 'hidden'}><ExpensePoliciesTab /></div>}
          </Card>
        </div>
      </div>
    </div>
  );
}
