import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  Building,
  UserCheck,
  FileText,
  CreditCard,
  Plus,
  Edit2,
  Trash2,
  CheckCircle,
  ArrowLeft,
  Mail,
  Phone,
  Layers,
  Sparkles,
  AlertCircle,
  Copy,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Card, CardBody } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { Tabs } from '@/components/ui/Tabs';
import { EmptyState } from '@/components/ui/EmptyState';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { formatCurrency, formatDate } from '@/lib/format';
import {
  masterdataApi,
  extractResults,
  type Customer,
  type CustomerContact,
  type Contract,
  type RateCard,
  type RateCardLine,
  type VehicleType,
} from '@/lib/masterdataApi';
import { financeApi, type CustomerCreditPosition } from '@/lib/financeApi';
import { opsApi, type Job } from '@/lib/opsApi';
import { billingApi, type Invoice } from '@/lib/billingApi';
import {
  adminApi,
  type Currency,
  type TaxCode,
} from '@/lib/adminApi';
import { DocumentsPanel } from '@/components/masterdata/DocumentsPanel';
import { CustomerModal } from './components/CustomerModal';
import { ContactModal } from './components/ContactModal';
import { ContractModal } from './components/ContractModal';
import { RateCardModal } from './components/RateCardModal';
import { RateCardLineModal } from './components/RateCardLineModal';
import { Customer360View } from '@/pages/crm';

function formatUnit(unit: string | undefined | null) {
  if (!unit) return '—';
  let cleaned = unit.trim();
  if (/^per\s+per_/i.test(cleaned)) {
    cleaned = cleaned.replace(/^per\s+/i, '');
  }
  const u = cleaned.toLowerCase();
  if (u === 'per_trip' || u === 'trip') return 'Per trip';
  if (u === 'per_day' || u === 'day') return 'Per day';
  if (u === 'per_month' || u === 'month') return 'Per month';
  if (u === 'per_km' || u === 'km') return 'Per km';
  if (u === 'per_tonne' || u === 'tonne') return 'Per tonne';
  return cleaned.replace(/_/g, ' ');
}

export function CustomerDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const { can, isCrmEnabled } = useAuth();
  const toast = useToast();

  const [tab, setTab] = useState<
    'contracts' | 'jobs' | 'invoices' | 'credit' | 'contacts' | 'overview' | 'documents' | '360'
  >('contracts');
  const [visitedTabs, setVisitedTabs] = useState<Set<string>>(() => new Set(['contracts']));
  useEffect(() => {
    setVisitedTabs((prev) => (prev.has(tab) ? prev : new Set(prev).add(tab)));
  }, [tab]);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [creditPosition, setCreditPosition] = useState<CustomerCreditPosition | null>(null);
  const [contacts, setContacts] = useState<CustomerContact[]>([]);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [selectedContractId, setSelectedContractId] = useState<string>('');
  const [rateCards, setRateCards] = useState<RateCard[]>([]);
  const [selectedRateCardId, setSelectedRateCardId] = useState<string>('');
  const [rateCardLines, setRateCardLines] = useState<RateCardLine[]>([]);
  const [vehicleTypes, setVehicleTypes] = useState<VehicleType[]>([]);
  const [currencies, setCurrencies] = useState<Currency[]>([]);
  const [taxCodes, setTaxCodes] = useState<TaxCode[]>([]);
  const [loading, setLoading] = useState(true);

  // Modals
  const [showEditCustomer, setShowEditCustomer] = useState(false);
  const [showContactModal, setShowContactModal] = useState(false);
  const [editingContact, setEditingContact] = useState<CustomerContact | null>(null);

  const [showContractModal, setShowContractModal] = useState(false);
  const [editingContract, setEditingContract] = useState<Contract | null>(null);

  const [showRateCardModal, setShowRateCardModal] = useState(false);
  const [showLineModal, setShowLineModal] = useState(false);
  const [editingLine, setEditingLine] = useState<RateCardLine | null>(null);
  const [activatingRateCard, setActivatingRateCard] = useState(false);
  const [deletingRateCard, setDeletingRateCard] = useState(false);
  const [cloningRateCard, setCloningRateCard] = useState(false);

  const getContractTypeLabel = (type?: string): string => {
    if (!type) return '';
    const labels: Record<string, string> = {
      per_trip: 'Per Trip Rate Agreement',
      service_agreement: 'General Service Agreement',
      rental: 'Dedicated Fleet Rental',
    };
    return labels[type] || type.replace(/_/g, ' ');
  };

  const loadCustomerData = async (_signal?: AbortSignal) => {
    setLoading(true);
    try {
      const c = await masterdataApi.customers.get(id);
      setCustomer(c);

      void masterdataApi.vehicleTypes.list().then((res) => {
        setVehicleTypes(extractResults(res));
      }).catch(() => {});

      void adminApi.currencies.list().then((res) => {
        setCurrencies(extractResults(res));
      }).catch(() => {});

      void adminApi.taxCodes.list().then((res) => {
        setTaxCodes(extractResults(res));
      }).catch(() => {});

      const [contactsRes, contractsRes, jobsRes, invoicesRes] = await Promise.allSettled([
        masterdataApi.customerContacts.list({ customer: id }),
        masterdataApi.contracts.list({ customer: id }),
        opsApi.jobs.list({ customer: id, page_size: 100 }),
        billingApi.invoices.list({ customer: id, page_size: 100 }),
      ]);

      if (contactsRes.status === 'fulfilled') {
        setContacts(extractResults(contactsRes.value).filter((ct) => ct.customer === id));
      }
      if (contractsRes.status === 'fulfilled') {
        const ctrs = extractResults(contractsRes.value).filter((ct) => ct.customer === id);
        setContracts(ctrs);
        if (ctrs.length > 0 && !selectedContractId) {
          setSelectedContractId(ctrs[0].id);
        }
      }
      if (jobsRes.status === 'fulfilled') {
        setJobs(
          extractResults(jobsRes.value).filter(
            (j) => j.customer === id || (j as any).customer_id === id,
          ),
        );
      }
      if (invoicesRes.status === 'fulfilled') {
        const invs = extractResults<Invoice>(invoicesRes.value as any);
        setInvoices(
          invs.filter(
            (i: any) => i.customer === id || i.customer_id === id,
          ),
        );
      }

      try {
        const credit = await financeApi.creditPosition.get(id);
        setCreditPosition(credit);
      } catch {
        setCreditPosition(null);
      }
    } catch {
      setCustomer(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const ctrl = new AbortController();
    void loadCustomerData(ctrl.signal);
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  // When selectedContractId changes, load its rate cards
  useEffect(() => {
    if (!selectedContractId) {
      setRateCards([]);
      setSelectedRateCardId('');
      setRateCardLines([]);
      return;
    }

    masterdataApi.rateCards.list({ contract: selectedContractId }).then((res) => {
      const allCards = extractResults(res);
      const cards = allCards.filter((rc) => !rc.contract || rc.contract === selectedContractId);
      setRateCards(cards);
      // Select active card first, otherwise the first card
      const active = cards.find((rc) => rc.status === 'active') || cards[0];
      if (active) {
        setSelectedRateCardId(active.id);
        setRateCardLines(active.lines || []);
      } else {
        setSelectedRateCardId('');
        setRateCardLines([]);
      }
    }).catch(() => {});
  }, [selectedContractId]);

  // When selectedRateCardId changes, load or set lines
  useEffect(() => {
    if (!selectedRateCardId) {
      setRateCardLines([]);
      return;
    }
    const currentCard = rateCards.find((r) => r.id === selectedRateCardId);
    if (currentCard?.lines && currentCard.lines.length > 0) {
      setRateCardLines(currentCard.lines);
    } else {
      masterdataApi.rateCardLines.list({ rate_card: selectedRateCardId }).then((res) => {
        setRateCardLines(extractResults(res));
      }).catch(() => {});
    }
  }, [selectedRateCardId, rateCards]);

  const handleActivateRateCard = async (rcId: string) => {
    setActivatingRateCard(true);
    try {
      await masterdataApi.rateCards.activate(rcId);
      toast({ type: 'success', title: 'Rate card activated as current active tariff' });
      // Reload rate cards for this contract
      const res = await masterdataApi.rateCards.list({ contract: selectedContractId });
      const cards = extractResults(res).filter((rc) => !rc.contract || rc.contract === selectedContractId);
      setRateCards(cards);
      setSelectedRateCardId(rcId);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not activate rate card',
        description: err instanceof Error ? err.message : 'Action failed',
      });
    } finally {
      setActivatingRateCard(false);
    }
  };

  const handleDeleteRateCard = async (rcId: string) => {
    if (!window.confirm('Delete this draft rate card version?')) return;
    setDeletingRateCard(true);
    try {
      await masterdataApi.rateCards.delete(rcId);
      toast({ type: 'success', title: 'Draft rate card removed' });
      const res = await masterdataApi.rateCards.list({ contract: selectedContractId });
      const cards = extractResults(res).filter((rc) => !rc.contract || rc.contract === selectedContractId);
      setRateCards(cards);
      const active = cards.find((rc) => rc.status === 'active') || cards[0];
      setSelectedRateCardId(active?.id || '');
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not delete rate card',
        description: err instanceof Error ? err.message : 'Action failed',
      });
    } finally {
      setDeletingRateCard(false);
    }
  };

  const handleNewVersionRateCard = async (rcId: string) => {
    setCloningRateCard(true);
    try {
      const newCard = await masterdataApi.rateCards.newVersion(rcId);
      toast({ type: 'success', title: 'New draft rate card version created' });
      const res = await masterdataApi.rateCards.list({ contract: selectedContractId });
      const cards = extractResults(res).filter((rc) => !rc.contract || rc.contract === selectedContractId);
      setRateCards(cards);
      setSelectedRateCardId(newCard.id);
    } catch (err) {
      toast({
        type: 'error',
        title: 'Could not create new version',
        description: err instanceof Error ? err.message : 'Action failed',
      });
    } finally {
      setCloningRateCard(false);
    }
  };

  const handleDeleteContact = async (contactId: string) => {
    if (!window.confirm('Delete this contact?')) return;
    try {
      await masterdataApi.customerContacts.delete(contactId);
      toast({ type: 'success', title: 'Contact removed' });
      const contactsRes = await masterdataApi.customerContacts.list({ customer: id });
      setContacts(extractResults(contactsRes));
    } catch (err) {
      toast({ type: 'error', title: 'Could not delete contact', description: err instanceof Error ? err.message : '' });
    }
  };

  const handleDeleteLine = async (lineId: string) => {
    if (!window.confirm('Remove this tariff line item?')) return;
    try {
      await masterdataApi.rateCardLines.delete(lineId);
      toast({ type: 'success', title: 'Rate line removed' });
      const linesRes = await masterdataApi.rateCardLines.list({ rate_card: selectedRateCardId });
      setRateCardLines(extractResults(linesRes));
    } catch (err) {
      toast({ type: 'error', title: 'Could not delete rate line', description: err instanceof Error ? err.message : '' });
    }
  };

  if (loading) {
    return <div className="p-10 text-center text-sm text-slate-400">Loading customer account...</div>;
  }

  if (!customer) {
    return (
      <div>
        <PageHeader title="Customer Not Found" breadcrumbs={[{ label: 'Customers', to: '/app/customers' }]} />
        <Card>
          <EmptyState
            title="Customer not found"
            description="The requested customer does not exist or has been removed."
            action={
              <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate('/app/customers')}>
                Back to Customers
              </Button>
            }
          />
        </Card>
      </div>
    );
  }

  const selectedContract = contracts.find((c) => c.id === selectedContractId) || contracts[0];
  const selectedRateCard = rateCards.find((r) => r.id === selectedRateCardId);

  return (
    <div>
      <PageHeader
        title={customer.name}
        description={`Code: ${customer.customer_code} · NTN: ${customer.ntn || '—'} · STRN: ${customer.strn || customer.tax_registration_no || '—'}${customer.cnic ? ` · CNIC: ${customer.cnic}` : ''} · Credit Limit: ${customer.credit_limit ? formatCurrency(customer.credit_limit) : 'No limit'}`}
        breadcrumbs={[
          { label: 'Master Data' },
          { label: 'Customers', to: '/app/customers' },
          { label: customer.name },
        ]}
        actions={
          can('customers:write') ? (
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" icon={Edit2} onClick={() => setShowEditCustomer(true)}>
                Edit Account
              </Button>
            </div>
          ) : undefined
        }
      />

      {/* Credit Limit Exceeded Warning Banner */}
      {creditPosition && parseFloat(creditPosition.available || '0') < 0 && (
        <div className="mb-5 flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50/90 p-4 text-xs text-rose-900 shadow-xs">
          <div className="flex items-start gap-2.5">
            <AlertCircle size={18} className="mt-0.5 shrink-0 text-rose-600" />
            <div>
              <h4 className="font-bold text-rose-950 text-sm">Authorized Credit Limit Exceeded</h4>
              <p className="mt-1">
                Outstanding receivables of <strong>{formatCurrency(parseFloat(creditPosition.ar_balance))}</strong> plus unposted charges of <strong>{formatCurrency(parseFloat(creditPosition.unposted_invoices))}</strong> exceed this customer's credit limit of <strong>{formatCurrency(parseFloat(creditPosition.credit_limit))}</strong> by <strong className="text-rose-700">{formatCurrency(Math.abs(parseFloat(creditPosition.available)))}</strong>.
              </p>
            </div>
          </div>
          <Link
            to="/app/finance/invoices"
            className="shrink-0 rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-700 shadow-xs text-xs"
          >
            Review Invoices
          </Link>
        </div>
      )}

      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Authorized Credit Limit</p>
          <p className="mt-1 font-display text-xl font-bold text-brand-950">
            {creditPosition
              ? formatCurrency(parseFloat(creditPosition.credit_limit))
              : customer.credit_limit
                ? formatCurrency(customer.credit_limit)
                : 'Unlimited'}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Outstanding AR Balance</p>
          <p className="mt-1 font-display text-xl font-bold text-amber-800">
            {creditPosition ? formatCurrency(parseFloat(creditPosition.ar_balance)) : '—'}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Available Credit</p>
          <p
            className={`mt-1 font-display text-xl font-bold ${
              creditPosition && parseFloat(creditPosition.available || '0') < 0
                ? 'text-rose-600'
                : 'text-emerald-700'
            }`}
          >
            {creditPosition ? formatCurrency(parseFloat(creditPosition.available)) : 'Unlimited'}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Contracts</p>
          <p className="mt-1 font-display text-xl font-bold text-brand-800">{contracts.length}</p>
        </Card>
      </div>

      <Card className="mb-5">
        <Tabs
          className="px-5 pt-3"
          value={tab}
          onChange={(t) => setTab(t as any)}
          tabs={[
            { id: 'contracts', label: 'Contracts & Rate Cards', count: contracts.length },
            { id: 'jobs', label: 'Operations Jobs', count: jobs.length },
            { id: 'invoices', label: 'Billing Invoices', count: invoices.length },
            { id: 'credit', label: 'Credit & Exposure' },
            { id: 'contacts', label: 'Key Contacts', count: contacts.length },
            { id: 'overview', label: 'Corporate Overview' },
            { id: 'documents', label: 'Documents & Compliance' },
            ...(isCrmEnabled ? [{ id: '360' as const, label: '360° View' }] : []),
          ]}
        />

        {/* Tab: Contracts & Rate Cards */}
        {visitedTabs.has('contracts') && (
        <div className={tab === 'contracts' ? undefined : 'hidden'}>
          <CardBody className="p-0">
            <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-sm font-semibold text-brand-950">Commercial Agreements & Tariffs</h3>
                <p className="text-xs text-slate-500">Manage client freight contracts, active rate cards, and lane pricing.</p>
              </div>
              {can('customers:write') && (
                <Button
                  variant="primary"
                  size="sm"
                  icon={Plus}
                  onClick={() => {
                    setEditingContract(null);
                    setShowContractModal(true);
                  }}
                >
                  New Contract
                </Button>
              )}
            </div>

            {contracts.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">
                No contracts registered for this customer. Create a contract to define freight rate cards.
              </div>
            ) : (
              <div className="p-4 space-y-6">
                {/* Contract Selector Tabs */}
                <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-3">
                  <span className="text-xs font-semibold text-slate-500 mr-2">Contracts:</span>
                  {contracts.map((c) => {
                    const isSelected = c.id === selectedContract?.id;
                    return (
                      <button
                        key={c.id}
                        onClick={() => setSelectedContractId(c.id)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                          isSelected
                            ? 'bg-brand-900 text-white shadow-xs'
                            : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                        }`}
                      >
                        {c.contract_no} ({getContractTypeLabel(c.contract_type)})
                      </button>
                    );
                  })}
                </div>

                {selectedContract && (
                  <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-slate-200/60 pb-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <h4 className="font-semibold text-brand-950">{selectedContract.contract_no}</h4>
                          <Badge tone={selectedContract.status === 'active' ? 'success' : 'neutral'}>
                            {selectedContract.status || 'Active'}
                          </Badge>
                          <Badge tone="brand">{getContractTypeLabel(selectedContract.contract_type)}</Badge>
                        </div>
                        <p className="text-xs text-slate-500 mt-0.5">
                          Period: {formatDate(selectedContract.start_date, 'short')} —{' '}
                          {selectedContract.end_date ? formatDate(selectedContract.end_date, 'short') : 'Ongoing'}
                        </p>
                      </div>

                      {can('customers:write') && (
                        <div className="flex items-center gap-2">
                          <Button
                            variant="outline"
                            size="xs"
                            icon={Edit2}
                            onClick={() => {
                              setEditingContract(selectedContract);
                              setShowContractModal(true);
                            }}
                          >
                            Edit Contract
                          </Button>
                          <Button
                            variant="primary"
                            size="xs"
                            icon={Plus}
                            onClick={() => setShowRateCardModal(true)}
                          >
                            New Rate Card
                          </Button>
                        </div>
                      )}
                    </div>

                    {/* Rate Cards for this contract */}
                    <div className="mt-4">
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold text-slate-700">Rate Card Versions:</span>
                          {rateCards.map((rc) => {
                            const isCardActive = rc.status === 'active';
                            const isSelected = rc.id === selectedRateCardId;
                            return (
                              <button
                                key={rc.id}
                                onClick={() => setSelectedRateCardId(rc.id)}
                                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium border transition-colors ${
                                  isSelected
                                    ? 'border-brand-700 bg-brand-50 text-brand-900 font-semibold'
                                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                                }`}
                              >
                                {isCardActive && <CheckCircle size={12} className="text-emerald-600" />}
                                From: {formatDate(rc.valid_from, 'short')}
                                {rc.status && (
                                  <span className={`text-[10px] uppercase font-bold ${isCardActive ? 'text-emerald-700' : 'text-slate-400'}`}>
                                    [{rc.status}]
                                  </span>
                                )}
                              </button>
                            );
                          })}
                        </div>

                        {selectedRateCard && (
                          <div className="flex items-center gap-2">
                            {selectedRateCard.status === 'active' ? (
                              (can('customers:write') || can('ratecards:create')) && (
                                <Button
                                  variant="outline"
                                  size="xs"
                                  icon={Copy}
                                  loading={cloningRateCard}
                                  onClick={() => handleNewVersionRateCard(selectedRateCard.id)}
                                  className="text-brand-700 hover:bg-brand-50 border-brand-200"
                                >
                                  New Version
                                </Button>
                              )
                            ) : (
                              <>
                                {can('customers:write') && (
                                  <>
                                    <Button
                                      variant="outline"
                                      size="xs"
                                      icon={Sparkles}
                                      loading={activatingRateCard}
                                      onClick={() => handleActivateRateCard(selectedRateCard.id)}
                                      className="text-emerald-700 hover:bg-emerald-50 border-emerald-200"
                                    >
                                      Activate This Rate Card
                                    </Button>
                                    <Button
                                      variant="outline"
                                      size="xs"
                                      icon={Trash2}
                                      loading={deletingRateCard}
                                      onClick={() => handleDeleteRateCard(selectedRateCard.id)}
                                      className="text-rose-700 hover:bg-rose-50 border-rose-200"
                                    >
                                      Delete Draft
                                    </Button>
                                  </>
                                )}
                                {(can('customers:write') || can('ratecards:create')) && (
                                  <Button
                                    variant="outline"
                                    size="xs"
                                    icon={Plus}
                                    onClick={() => {
                                      setEditingLine(null);
                                      setShowLineModal(true);
                                    }}
                                  >
                                    Add Tariff Line
                                  </Button>
                                )}
                              </>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Rate Card Lines Table */}
                      {!selectedRateCard ? (
                        <div className="p-4 text-center text-xs text-slate-400 bg-white rounded-lg border border-slate-200">
                          No rate cards defined under this contract yet. Click &quot;New Rate Card&quot; to establish pricing.
                        </div>
                      ) : rateCardLines.length === 0 ? (
                        <div className="p-6 text-center text-xs text-slate-400 bg-white rounded-lg border border-slate-200">
                          No pricing lines in this rate card. Add lines to set per-trip or per-km charges by vehicle type and lane.
                        </div>
                      ) : (
                        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-xs">
                          <table className="w-full text-left text-xs">
                            <thead className="border-b border-slate-100 bg-slate-50 text-slate-500 font-medium">
                              <tr>
                                <th className="px-4 py-2.5">Charge Type</th>
                                <th className="px-4 py-2.5">Vehicle Type</th>
                                <th className="px-4 py-2.5">Route / Lane</th>
                                <th className="px-4 py-2.5">Billing Unit</th>
                                <th className="px-4 py-2.5 text-right">Agreed Rate</th>
                                <th className="px-4 py-2.5 text-right">Actions</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {rateCardLines.map((line) => (
                                <tr key={line.id} className="hover:bg-slate-50/50">
                                  <td className="px-4 py-2.5 font-semibold text-brand-950 capitalize">
                                    {line.charge_type.replace(/_/g, ' ')}
                                  </td>
                                  <td className="px-4 py-2.5 text-slate-700">
                                    {(line as any).vehicle_type_name || vehicleTypes.find((vt) => vt.id === line.vehicle_type || vt.code === line.vehicle_type_code)?.name || line.vehicle_type_code}
                                  </td>
                                  <td className="px-4 py-2.5 text-slate-600 font-mono">
                                    {line.route_code || 'All Routes (Flat)'}
                                  </td>
                                  <td className="px-4 py-2.5 text-slate-600">
                                    {formatUnit(line.unit)}
                                  </td>
                                  <td className="px-4 py-2.5 text-right font-bold text-slate-900">
                                    {formatCurrency(line.rate)}
                                  </td>
                                  <td className="px-4 py-2.5 text-right">
                                    {selectedRateCard.status === 'active' ? (
                                      <span className="text-[11px] text-slate-400 italic">Locked (Active)</span>
                                    ) : (
                                      (can('customers:write') || can('ratecards:create')) && (
                                        <div className="flex justify-end gap-1">
                                          <Button
                                            variant="ghost"
                                            size="xs"
                                            icon={Edit2}
                                            title="Edit line"
                                            onClick={() => {
                                              setEditingLine(line);
                                              setShowLineModal(true);
                                            }}
                                          />
                                          <Button
                                            variant="ghost"
                                            size="xs"
                                            icon={Trash2}
                                            title="Delete line"
                                            onClick={() => handleDeleteLine(line.id)}
                                            className="text-rose-600 hover:bg-rose-50"
                                          />
                                        </div>
                                      )
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </CardBody>
        </div>
        )}

        {/* Tab: Key Contacts */}
        {visitedTabs.has('contacts') && (
        <div className={tab === 'contacts' ? undefined : 'hidden'}>
          <CardBody className="p-0">
            <div className="flex items-center justify-between border-b border-slate-100 p-4">
              <div>
                <h3 className="text-sm font-semibold text-brand-950">Customer Contacts</h3>
                <p className="text-xs text-slate-500">Authorized personnel for dispatch, logistics coordination, and billing.</p>
              </div>
              {can('customers:write') && (
                <Button
                  variant="primary"
                  size="sm"
                  icon={Plus}
                  onClick={() => {
                    setEditingContact(null);
                    setShowContactModal(true);
                  }}
                >
                  Add Contact
                </Button>
              )}
            </div>

            {contacts.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400">
                No contacts on file. Add primary point of contact or dispatch contact.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {contacts.map((c) => (
                  <div key={c.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between hover:bg-slate-50/50">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-brand-950">{c.name}</span>
                        <Badge tone="brand" className="capitalize">
                          {c.contact_role}
                        </Badge>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-4 text-xs text-slate-500">
                        {c.phone && (
                          <span className="flex items-center gap-1">
                            <Phone size={12} /> {c.phone}
                          </span>
                        )}
                        {c.email && (
                          <span className="flex items-center gap-1">
                            <Mail size={12} /> {c.email}
                          </span>
                        )}
                      </div>
                    </div>

                    {can('customers:write') && (
                      <div className="flex items-center gap-1 self-end sm:self-center">
                        <Button
                          variant="ghost"
                          size="xs"
                          icon={Edit2}
                          onClick={() => {
                            setEditingContact(c);
                            setShowContactModal(true);
                          }}
                        />
                        <Button
                          variant="ghost"
                          size="xs"
                          icon={Trash2}
                          onClick={() => handleDeleteContact(c.id)}
                          className="text-rose-600 hover:bg-rose-50"
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        </div>
        )}

        {/* Tab: Credit & Exposure */}
        {visitedTabs.has('credit') && (
        <div className={tab === 'credit' ? undefined : 'hidden'}>
          <CardBody className="p-5 space-y-6">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-4">
              <div>
                <h3 className="text-sm font-semibold text-brand-950">Customer Credit Position & Subledger Exposure</h3>
                <p className="text-xs text-slate-500">Real-time AR balance, pending unposted invoices, and credit risk status.</p>
              </div>
              <div className="flex items-center gap-2">
                <Link
                  to="/app/finance/invoices"
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 shadow-xs"
                >
                  View Invoices
                </Link>
                <Link
                  to="/app/finance/balances"
                  className="rounded-lg bg-brand-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800 shadow-xs"
                >
                  Subledger Balances
                </Link>
              </div>
            </div>

            {creditPosition ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4">
                  <p className="text-xs font-medium text-slate-500">Authorized Credit Limit</p>
                  <p className="mt-1 font-mono text-xl font-bold text-slate-900">
                    {formatCurrency(parseFloat(creditPosition.credit_limit))}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Agreed commercial credit ceiling</p>
                </div>

                <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4">
                  <p className="text-xs font-medium text-slate-500">Outstanding AR (Receivables)</p>
                  <p className="mt-1 font-mono text-xl font-bold text-amber-700">
                    {formatCurrency(parseFloat(creditPosition.ar_balance))}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Total posted unpaid invoices</p>
                </div>

                <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4">
                  <p className="text-xs font-medium text-slate-500">Unposted Invoices</p>
                  <p className="mt-1 font-mono text-xl font-bold text-slate-800">
                    {formatCurrency(parseFloat(creditPosition.unposted_invoices))}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">Pending journal transmission</p>
                </div>

                <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4">
                  <p className="text-xs font-medium text-slate-500">Net Available Credit</p>
                  <p
                    className={`mt-1 font-mono text-xl font-bold ${
                      parseFloat(creditPosition.available) < 0 ? 'text-rose-600' : 'text-emerald-700'
                    }`}
                  >
                    {formatCurrency(parseFloat(creditPosition.available))}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {parseFloat(creditPosition.available) < 0 ? 'Limit breached' : 'Remaining capacity'}
                  </p>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-8 text-center text-xs text-slate-400">
                Credit position telemetry is not yet active for this customer account.
              </div>
            )}
          </CardBody>
        </div>
        )}

        {/* Tab: Overview */}
        {visitedTabs.has('overview') && (
        <div className={tab === 'overview' ? undefined : 'hidden'}>
          <CardBody className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
            <InfoItem icon={Building} label="Company Account Name" value={customer.name} />
            <InfoItem icon={Building} label="Customer System Code" value={customer.customer_code} />
            <InfoItem icon={CheckCircle} label="Account Status" value={customer.status ? (customer.status.charAt(0).toUpperCase() + customer.status.slice(1)) : 'Active'} />
            <InfoItem icon={FileText} label="NTN" value={customer.ntn || '—'} />
            <InfoItem icon={FileText} label="STRN" value={customer.strn || customer.tax_registration_no || 'Not registered'} />
            {customer.cnic && <InfoItem icon={FileText} label="CNIC" value={customer.cnic} />}
            <InfoItem icon={CreditCard} label="Credit Limit" value={customer.credit_limit ? formatCurrency(customer.credit_limit) : 'No limit'} />
            <InfoItem icon={CreditCard} label="Payment Terms" value={customer.payment_terms_days !== undefined && customer.payment_terms_days !== null ? `${customer.payment_terms_days} days` : '0 days (Immediate)'} />
            <InfoItem icon={Layers} label="Billing Cycle" value={(customer.billing_cycle as string) === 'weekly' ? 'Weekly' : customer.billing_cycle === 'monthly' ? 'Monthly' : 'Per Trip'} />
            <InfoItem icon={CreditCard} label="Default Currency" value={currencies.find((c) => c.id === customer.currency)?.code || customer.currency || 'PKR'} />
            <InfoItem icon={FileText} label="Default Tax Code" value={taxCodes.find((t) => t.id === customer.default_tax_code)?.name || customer.default_tax_code || 'Sales Tax (Standard)'} />
            <InfoItem icon={Layers} label="Allocated Scope" value={customer.owner_branch ? 'Branch Allocated' : 'Company Wide'} />
            <InfoItem icon={UserCheck} label="Key Contacts" value={`${contacts.length} person(s)`} />
          </CardBody>
        </div>
        )}

        {/* Tab: Documents */}
        {visitedTabs.has('documents') && (
        <div className={tab === 'documents' ? undefined : 'hidden'}>
          <div className="p-4">
            <DocumentsPanel
              entityType="customer"
              entityId={customer.id}
              companyId={customer.company}
            />
          </div>
        </div>
        )}
        {/* Tab: Operations Jobs */}
        {visitedTabs.has('jobs') && (
        <div className={tab === 'jobs' ? undefined : 'hidden'}>
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Customer Operations Jobs</h3>
                <p className="text-xs text-slate-500">Freight jobs and service orders executed for {customer.name}.</p>
              </div>
              <Link to="/app/jobs">
                <Button variant="outline" size="xs">
                  Jobs Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Jobs</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{jobs.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Active / In Progress</p>
                <p className="mt-0.5 text-lg font-bold text-brand-600">
                  {jobs.filter((j) => j.status === 'assigned' || j.status === 'ready' || j.status === 'dispatched' || j.status === 'in_transit').length}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Completed Jobs</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-600">
                  {jobs.filter((j) => j.status === 'delivered' || j.status === 'trip_closed' || j.status === 'invoiced').length}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Agreed Charges</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">
                  {formatCurrency(
                    jobs.reduce((acc, j) => acc + (Number((j as any).total_amount || (j as any).total_charges || 0)), 0),
                  )}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Job #</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Scope / Cargo</th>
                    <th className="p-3">Route (Origin → Destination)</th>
                    <th className="p-3">Scheduled Date</th>
                    <th className="p-3">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {jobs.map((j) => (
                    <tr key={j.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-semibold">
                        <Link to="/app/jobs" className="text-brand-800 hover:underline">
                          {j.job_no || j.id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="p-3">
                        <StatusBadge status={j.status} />
                      </td>
                      <td className="p-3 text-slate-700 max-w-xs truncate">{(j as any).cargo_description || (j as any).notes || 'General Freight'}</td>
                      <td className="p-3 text-slate-600">
                        {(j as any).pickup_city || (j as any).origin_city || '—'} → {(j as any).delivery_city || (j as any).destination_city || '—'}
                      </td>
                      <td className="p-3 text-slate-600">
                        {(j as any).planned_date || (j as any).pickup_date ? formatDate((j as any).planned_date || (j as any).pickup_date, 'short') : '—'}
                      </td>
                      <td className="p-3 text-slate-400">
                        {j.created_at ? formatDate(j.created_at, 'short') : '—'}
                      </td>
                    </tr>
                  ))}
                  {jobs.length === 0 && (
                    <tr>
                      <td colSpan={6} className="p-6 text-center text-slate-400 italic">
                        No operations jobs logged for this customer.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        )}

        {/* Tab: Billing Invoices */}
        {visitedTabs.has('invoices') && (
        <div className={tab === 'invoices' ? undefined : 'hidden'}>
          <div className="p-4 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Customer Invoices & Statement</h3>
                <p className="text-xs text-slate-500">Tax invoices, credit notes, and settlement receivables for {customer.name}.</p>
              </div>
              <Link to="/app/finance/invoices">
                <Button variant="outline" size="xs">
                  Invoices Desk
                </Button>
              </Link>
            </div>

            {/* KPI Summary */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Invoices</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">{invoices.length}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Approved / Issued</p>
                <p className="mt-0.5 text-lg font-bold text-emerald-600">
                  {invoices.filter((inv) => inv.status === 'approved').length}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">Total Billed</p>
                <p className="mt-0.5 text-lg font-bold text-slate-900">
                  {formatCurrency(invoices.reduce((acc, inv) => acc + (Number(inv.total_amount || 0)), 0))}
                </p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] font-medium text-slate-500">AR Balance Due</p>
                <p className="mt-0.5 text-lg font-bold text-rose-600">
                  {formatCurrency(invoices.reduce((acc, inv) => acc + (Number((inv as any).balance ?? inv.total_amount ?? 0)), 0))}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                  <tr>
                    <th className="p-3">Invoice #</th>
                    <th className="p-3">Invoice Date</th>
                    <th className="p-3">Due Date</th>
                    <th className="p-3 text-right">Subtotal</th>
                    <th className="p-3 text-right">Sales Tax</th>

                    <th className="p-3 text-right">Total Amount</th>
                    <th className="p-3 text-right">Balance Due</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {invoices.map((inv) => (
                    <tr key={inv.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-semibold">
                        <Link to={`/app/finance/invoices/${inv.id}`} className="text-brand-800 hover:underline">
                          {inv.invoice_no || inv.id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="p-3 text-slate-700">{formatDate(inv.invoice_date, 'short')}</td>
                      <td className="p-3 text-slate-600">{inv.due_date ? formatDate(inv.due_date, 'short') : '—'}</td>
                      <td className="p-3 text-right font-mono text-slate-700">
                        {formatCurrency(Number(inv.subtotal || 0))}
                      </td>
                      <td className="p-3 text-right font-mono text-slate-600">
                        {formatCurrency(Number(inv.tax_amount || 0))}
                      </td>
                      <td className="p-3 text-right font-mono font-bold text-slate-900">
                        {formatCurrency(Number(inv.total_amount || 0))}
                      </td>
                      <td className="p-3 text-right font-mono font-semibold text-rose-600">
                        {formatCurrency(Number((inv as any).balance ?? inv.total_amount ?? 0))}
                      </td>
                      <td className="p-3">
                        <StatusBadge status={inv.status} />
                      </td>
                    </tr>
                  ))}
                  {invoices.length === 0 && (
                    <tr>
                      <td colSpan={8} className="p-6 text-center text-slate-400 italic">
                        No billing invoices generated for this customer yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        )}

        {/* Tab: Customer 360 View */}
        {visitedTabs.has('360') && isCrmEnabled && (
        <div className={tab === '360' ? undefined : 'hidden'}>
          <div className="p-4">
            <Customer360View customerId={id} />
          </div>
        </div>
        )}
      </Card>

      {/* Edit Customer Modal */}
      <CustomerModal
        open={showEditCustomer}
        onClose={() => setShowEditCustomer(false)}
        customer={customer}
        onSaved={(updated) => setCustomer(updated)}
      />

      {/* Add / Edit Contact Modal */}
      <ContactModal
        open={showContactModal}
        onClose={() => setShowContactModal(false)}
        customerId={customer.id}
        contact={editingContact}
        onSaved={async () => {
          const res = await masterdataApi.customerContacts.list({ customer: id });
          setContacts(extractResults(res));
        }}
      />

      {/* Add / Edit Contract Modal */}
      <ContractModal
        open={showContractModal}
        onClose={() => setShowContractModal(false)}
        customerId={customer.id}
        companyId={customer.company}
        contract={editingContract}
        onSaved={async (saved) => {
          const res = await masterdataApi.contracts.list({ customer: id });
          const ctrs = extractResults(res);
          setContracts(ctrs);
          setSelectedContractId(saved.id);
        }}
      />

      {/* New Rate Card Modal */}
      {selectedContract && (
        <RateCardModal
          open={showRateCardModal}
          onClose={() => setShowRateCardModal(false)}
          contractId={selectedContract.id}
          existingCards={rateCards}
          onSaved={async (saved) => {
            const res = await masterdataApi.rateCards.list({ contract: selectedContract.id });
            const cards = extractResults(res).filter((rc) => !rc.contract || rc.contract === selectedContract.id);
            setRateCards(cards);
            setSelectedRateCardId(saved.id);
          }}
        />
      )}

      {/* Add / Edit Rate Card Line Modal */}
      {selectedRateCard && (
        <RateCardLineModal
          open={showLineModal}
          onClose={() => setShowLineModal(false)}
          rateCardId={selectedRateCard.id}
          line={editingLine}
          onSaved={async () => {
            const res = await masterdataApi.rateCardLines.list({ rate_card: selectedRateCard.id });
            setRateCardLines(extractResults(res));
          }}
        />
      )}
    </div>
  );
}

function InfoItem({ icon: Icon, label, value }: { icon: any; label: string; value: string }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white text-brand-700 shadow-xs">
        <Icon size={17} />
      </span>
      <div>
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <p className="mt-0.5 text-sm font-semibold text-brand-950">{value}</p>
      </div>
    </div>
  );
}
