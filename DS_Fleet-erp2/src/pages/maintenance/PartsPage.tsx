import { useEffect, useMemo, useState, useCallback } from 'react';
import {
  AlertTriangle,
  ArrowDownRight,
  Building2,
  Plus,
  Warehouse,
} from 'lucide-react';
import { PageHeader } from '@/components/layout/PageHeader';
import { Toolbar } from '@/components/ui/Toolbar';
import { SearchInput } from '@/components/ui/SearchInput';
import { Select, Field, Input, Textarea } from '@/components/ui/Field';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { DataTable, type Column } from '@/components/ui/DataTable';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { useAuth } from '@/lib/auth';
import { useBranches } from '@/lib/useBranches';
import { formatCurrency, formatDate } from '@/lib/utils';
import {
  maintenanceApi,
  type Part,
  type PartCategory,
  type StockLocation,
  type StockBalance,
  type StockMovement,
  type Requisition,
  type PurchaseRequest,
} from '@/lib/maintenanceApi';
import { masterdataApi, type VendorLookupItem } from '@/lib/masterdataApi';

export function PartsPage() {
  const { can, currentCompany, user } = useAuth();
  const { branches } = useBranches();
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<
    'catalogue' | 'locations' | 'movements' | 'requisitions' | 'purchase_requests' | 'low_stock'
  >('catalogue');
  const [visitedTabs, setVisitedTabs] = useState<Set<string>>(() => new Set(['catalogue']));
  useEffect(() => {
    setVisitedTabs((prev) => (prev.has(activeTab) ? prev : new Set(prev).add(activeTab)));
  }, [activeTab]);

  // Data states
  const [parts, setParts] = useState<Part[]>([]);
  const [categories, setCategories] = useState<PartCategory[]>([]);
  const [locations, setLocations] = useState<StockLocation[]>([]);
  const [balances, setBalances] = useState<StockBalance[]>([]);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [requisitions, setRequisitions] = useState<Requisition[]>([]);
  const [purchaseRequests, setPurchaseRequests] = useState<PurchaseRequest[]>([]);
  const [lowStockParts, setLowStockParts] = useState<Part[]>([]);
  const [vendors, setVendors] = useState<VendorLookupItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('');

  // Modals
  const [showNewPart, setShowNewPart] = useState(false);
  const [showNewLocation, setShowNewLocation] = useState(false);
  const [showMovement, setShowMovement] = useState(false);
  const [showNewReqModal, setShowNewReqModal] = useState(false);
  const [showIssueModal, setShowIssueModal] = useState(false);
  const [selectedReqForIssue, setSelectedReqForIssue] = useState<Requisition | null>(null);
  const [showNewPRModal, setShowNewPRModal] = useState(false);
  const [showReceivePRModal, setShowReceivePRModal] = useState(false);
  const [selectedPRForReceive, setSelectedPRForReceive] = useState<PurchaseRequest | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Requisitions Form State
  const [reqLocationId, setReqLocationId] = useState('');
  const [reqPartId, setReqPartId] = useState('');
  const [reqQuantity, setReqQuantity] = useState('');
  const [reqNotes, setReqNotes] = useState('');
  const [issueQty, setIssueQty] = useState('');

  // Purchase Requests Form State
  const [prVendorId, setPrVendorId] = useState('');
  const [prPartId, setPrPartId] = useState('');
  const [prQuantity, setPrQuantity] = useState('');
  const [prUnitCost, setPrUnitCost] = useState('');
  const [prNotes, setPrNotes] = useState('');
  const [recvLocationId, setRecvLocationId] = useState('');
  const [recvQty, setRecvQty] = useState('');
  const [recvUnitCost, setRecvUnitCost] = useState('');


  // New Part form
  const [partNo, setPartNo] = useState('');
  const [partName, setPartName] = useState('');
  const [partCatId, setPartCatId] = useState('');
  const [unitOfMeasure, setUnitOfMeasure] = useState('EA');
  const [minStock, setMinStock] = useState('5');
  const [prefVendorId, setPrefVendorId] = useState('');

  // New Location form
  const [locCode, setLocCode] = useState('');
  const [locName, setLocName] = useState('');
  const [locBranchId, setLocBranchId] = useState('');

  // Stock Movement form
  const [movPartId, setMovPartId] = useState('');
  const [movLocationId, setMovLocationId] = useState('');
  const [movType, setMovType] = useState<'receipt' | 'issue' | 'return' | 'adjustment' | 'scrap'>('receipt');
  const [movQuantity, setMovQuantity] = useState('');
  const [movUnitCost, setMovUnitCost] = useState('');
  const [movReason, setMovReason] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [pRes, cRes, lRes, bRes, mRes, vRes, reqRes, prRes] = await Promise.all([
        maintenanceApi.parts.list({ page_size: 250 }),
        maintenanceApi.partCategories.list({ page_size: 100 }),
        maintenanceApi.stockLocations.list({ page_size: 100 }),
        maintenanceApi.stockBalances.list({ page_size: 500 }),
        maintenanceApi.stockMovements.list({ page_size: 250 }),
        masterdataApi.vendors.lookup(),
        maintenanceApi.requisitions.list({ page_size: 200 }).catch(() => ({ count: 0, results: [] })),
        maintenanceApi.purchaseRequests.list({ page_size: 200 }).catch(() => ({ count: 0, results: [] })),
      ]);
      setParts(pRes.results || []);
      setCategories(cRes.results || []);
      setLocations(lRes.results || []);
      setBalances(bRes.results || []);
      setMovements(mRes.results || []);
      setVendors(Array.isArray(vRes) ? vRes : []);
      setRequisitions(reqRes.results || []);
      setPurchaseRequests(prRes.results || []);


      const compId = currentCompany?.id || user?.companies[0]?.id;
      if (compId) {
        try {
          const ls = await maintenanceApi.parts.lowStock(compId);
          setLowStockParts(Array.isArray(ls) ? ls : []);
        } catch {
          // graceful fallback
          setLowStockParts([]);
        }
      }
    } catch {
      toast({ type: 'error', title: 'Failed to load inventory data' });
    } finally {
      setLoading(false);
    }
  }, [currentCompany?.id, user?.companies, toast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Filtered Parts
  const filteredParts = useMemo(() => {
    return parts.filter((p) => {
      if (catFilter && p.part_category !== catFilter) return false;
      if (search) {
        const q = search.toLowerCase();
        if (!p.name.toLowerCase().includes(q) && !p.part_no.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [parts, catFilter, search]);

  // Summary Metrics strictly from filtered/current set
  const summary = useMemo(() => {
    const totalInventoryValue = balances.reduce((acc, b) => {
      const qty = parseFloat(b.quantity_on_hand || '0');
      const avgCost = parseFloat(b.average_unit_cost || '0');
      return acc + qty * avgCost;
    }, 0);

    return {
      totalParts: filteredParts.length,
      lowStockCount: lowStockParts.length,
      totalLocations: locations.length,
      inventoryValue: totalInventoryValue,
    };
  }, [filteredParts, lowStockParts, locations, balances]);

  // Create Part
  const handleCreatePart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!partNo.trim() || !partName.trim() || !partCatId) {
      toast({ type: 'error', title: 'Part No, Name, and Category are required' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.parts.create({
        company: currentCompany?.id || user?.companies[0]?.id || '',
        part_no: partNo.trim().toUpperCase(),
        name: partName.trim(),
        part_category: partCatId,
        unit_of_measure: unitOfMeasure,
        min_stock_level: minStock,
        preferred_vendor: prefVendorId || null,
      });
      toast({ type: 'success', title: 'Part created successfully' });
      setShowNewPart(false);
      setPartNo('');
      setPartName('');
      setPartCatId('');
      setPrefVendorId('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to create part',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Create Location
  const handleCreateLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!locCode.trim() || !locName.trim() || !locBranchId) {
      toast({ type: 'error', title: 'Code, Name, and Branch are required' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.stockLocations.create({
        company: currentCompany?.id || user?.companies[0]?.id || '',
        name: locCode.trim() ? `${locCode.trim().toUpperCase()} - ${locName.trim()}` : locName.trim(),
        branch: locBranchId,
      });
      toast({ type: 'success', title: 'Stock location added' });
      setShowNewLocation(false);
      setLocCode('');
      setLocName('');
      setLocBranchId('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to create location',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Post Movement
  const handlePostMovement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!movPartId || !movLocationId || !movQuantity) {
      toast({ type: 'error', title: 'Part, Location, and Quantity are required' });
      return;
    }
    if ((movType === 'adjustment' || movType === 'scrap') && !movReason.trim()) {
      toast({ type: 'error', title: 'Reason is strictly required for adjustment or scrap.' });
      return;
    }
    if ((movType === 'adjustment' || movType === 'scrap') && !can('inventory:adjust')) {
      toast({ type: 'error', title: 'Permission inventory:adjust required for adjustment or scrap.' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.stockMovements.create({
        part_id: movPartId,
        stock_location_id: movLocationId,
        movement_type: movType,
        quantity: Number(movQuantity),
        unit_cost: movUnitCost ? Number(movUnitCost) : undefined,
        reason: movReason.trim() || undefined,
      });
      toast({ type: 'success', title: `Stock movement (${movType}) recorded` });
      setShowMovement(false);
      setMovPartId('');
      setMovLocationId('');
      setMovQuantity('');
      setMovUnitCost('');
      setMovReason('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to record movement',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Requisition Handlers
  const handleCreateRequisition = async (e: React.FormEvent) => {
    e.preventDefault();
    const compId = currentCompany?.id || user?.companies[0]?.id;
    if (!compId || !reqLocationId || !reqPartId || !reqQuantity) {
      toast({ type: 'error', title: 'Location, part, and quantity are required.' });
      return;
    }
    setSubmitting(true);
    try {
      const loc = locations.find((l) => l.id === reqLocationId);
      const req = await maintenanceApi.requisitions.create({
        company: compId,
        branch: loc?.branch || undefined,
        stock_location: reqLocationId,
      });
      await maintenanceApi.requisitions.createLine({
        requisition: req.id,
        part: reqPartId,
        quantity_requested: Number(reqQuantity),
      });
      toast({ type: 'success', title: `Requisition ${req.requisition_no} created in draft` });
      setShowNewReqModal(false);
      setReqPartId('');
      setReqLocationId('');
      setReqQuantity('');
      setReqNotes('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to create requisition',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitRequisition = async (req: Requisition) => {
    try {
      await maintenanceApi.requisitions.submit(req.id);
      toast({ type: 'success', title: 'Requisition submitted for approval' });
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to submit requisition',
        description: err instanceof Error ? err.message : undefined,
      });
    }
  };

  const handleOpenIssueModal = (req: Requisition) => {
    setSelectedReqForIssue(req);
    const line = req.lines?.[0];
    const remaining = line
      ? Math.max(0, parseFloat(line.quantity_requested || '0') - parseFloat(line.quantity_issued || '0'))
      : 1;
    setIssueQty(String(remaining));
    setShowIssueModal(true);
  };

  const handleIssueRequisition = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedReqForIssue) return;
    const line = selectedReqForIssue.lines?.[0];
    if (!line) {
      toast({ type: 'error', title: 'Requisition has no line items' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.requisitions.issue(selectedReqForIssue.id, [
        { requisition_line_id: line.id, quantity: Number(issueQty) },
      ]);
      toast({ type: 'success', title: 'Requisition issued successfully' });
      setShowIssueModal(false);
      setSelectedReqForIssue(null);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to issue requisition',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Purchase Request Handlers
  const handleCreatePR = async (e: React.FormEvent) => {
    e.preventDefault();
    const compId = currentCompany?.id || user?.companies[0]?.id;
    if (!compId || !prPartId || !prQuantity) {
      toast({ type: 'error', title: 'Part and quantity are required.' });
      return;
    }
    setSubmitting(true);
    try {
      const pr = await maintenanceApi.purchaseRequests.create({
        company: compId,
        vendor: prVendorId || undefined,
        notes: prNotes.trim() || undefined,
      });
      await maintenanceApi.purchaseRequests.createLine({
        purchase_request: pr.id,
        part: prPartId,
        quantity: Number(prQuantity),
        estimated_unit_cost: prUnitCost ? Number(prUnitCost) : undefined,
      });
      toast({ type: 'success', title: `Purchase Request ${pr.pr_no} created in draft` });
      setShowNewPRModal(false);
      setPrPartId('');
      setPrVendorId('');
      setPrQuantity('');
      setPrUnitCost('');
      setPrNotes('');
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to create purchase request',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitPR = async (pr: PurchaseRequest) => {
    try {
      await maintenanceApi.purchaseRequests.submit(pr.id);
      toast({ type: 'success', title: 'Purchase request submitted' });
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to submit purchase request',
        description: err instanceof Error ? err.message : undefined,
      });
    }
  };

  const handleOpenReceivePRModal = (pr: PurchaseRequest) => {
    setSelectedPRForReceive(pr);
    const line = (pr as any).lines?.[0];
    const remaining = line
      ? Math.max(0, parseFloat(line.quantity || '0') - parseFloat(line.quantity_received || '0'))
      : 1;
    setRecvQty(String(remaining));
    setRecvUnitCost(line?.estimated_unit_cost ? String(line.estimated_unit_cost) : '');
    setRecvLocationId(locations[0]?.id || '');
    setShowReceivePRModal(true);
  };

  const handleReceivePR = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPRForReceive || !recvLocationId) {
      toast({ type: 'error', title: 'Stock location is required to receive items' });
      return;
    }
    const line = (selectedPRForReceive as any).lines?.[0];
    if (!line) {
      toast({ type: 'error', title: 'Purchase request has no line items' });
      return;
    }
    setSubmitting(true);
    try {
      await maintenanceApi.purchaseRequests.receive(selectedPRForReceive.id, {
        stock_location_id: recvLocationId,
        lines: [
          {
            purchase_request_line_id: line.id,
            quantity: Number(recvQty),
            unit_cost: recvUnitCost ? Number(recvUnitCost) : undefined,
          },
        ],
      });
      toast({ type: 'success', title: 'Goods received and stock balances updated' });
      setShowReceivePRModal(false);
      setSelectedPRForReceive(null);
      void loadData();
    } catch (err) {
      toast({
        type: 'error',
        title: 'Failed to receive purchase request items',
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setSubmitting(false);
    }
  };

  // Requisition Columns
  const requisitionColumns: Column<Requisition>[] = [
    {
      key: 'requisition_no',
      header: 'Requisition #',
      render: (r) => (
        <div>
          <span className="font-mono text-xs font-semibold text-brand-700">{r.requisition_no}</span>
        </div>
      ),
    },
    {
      key: 'location',
      header: 'Location',
      render: (r) => {
        const loc = locations.find((l) => l.id === r.stock_location);
        return <span className="text-xs text-slate-700">{loc?.name || r.stock_location || '—'}</span>;
      },
    },
    {
      key: 'items',
      header: 'Items Requested',
      render: (r) => {
        const line = r.lines?.[0];
        if (!line) return <span className="text-xs text-slate-400 italic">No lines</span>;
        const part = parts.find((p) => p.id === line.part);
        return (
          <div className="text-xs">
            <span className="font-medium text-slate-900">{part ? `${part.part_no} — ${part.name}` : line.part}</span>
            <span className="text-slate-500 ml-2">
              (Qty: {line.quantity_requested} · Issued: {line.quantity_issued || 0})
            </span>
          </div>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'created_at',
      header: 'Created',
      render: (r) => <span className="text-xs text-slate-500">{formatDate(r.created_at, 'short')}</span>,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (r) => (
        <div className="flex items-center justify-end gap-1.5">
          {can('inventory:write') && r.status === 'draft' && (
            <Button size="xs" variant="outline" onClick={() => handleSubmitRequisition(r)}>
              Submit
            </Button>
          )}
          {can('inventory:write') && ((r.status as string) === 'approved' || (r.status as string) === 'partially_issued') && (
            <Button size="xs" variant="primary" onClick={() => handleOpenIssueModal(r)}>
              Issue
            </Button>
          )}
        </div>
      ),
    },
  ];

  // Purchase Request Columns
  const purchaseRequestColumns: Column<PurchaseRequest>[] = [
    {
      key: 'pr_no',
      header: 'PR #',
      render: (pr) => (
        <div>
          <span className="font-mono text-xs font-semibold text-brand-700">{pr.pr_no}</span>
        </div>
      ),
    },
    {
      key: 'vendor',
      header: 'Vendor',
      render: (pr) => {
        const ven = vendors.find((v) => v.id === pr.vendor);
        return <span className="text-xs text-slate-700">{ven ? `${ven.vendor_code} — ${ven.name}` : pr.vendor || '—'}</span>;
      },
    },
    {
      key: 'items',
      header: 'Items',
      render: (pr) => {
        const line = (pr as any).lines?.[0];
        if (!line) return <span className="text-xs text-slate-400 italic">No lines</span>;
        const part = parts.find((p) => p.id === line.part);
        return (
          <div className="text-xs">
            <span className="font-medium text-slate-900">{part ? `${part.part_no} — ${part.name}` : line.part}</span>
            <span className="text-slate-500 ml-2">
              (Qty: {line.quantity} · Recv: {line.quantity_received || 0})
            </span>
          </div>
        );
      },
    },
    {
      key: 'total_amount',
      header: 'Total Amount',
      align: 'right',
      render: (pr) => (
        <span className="font-semibold text-slate-900">
          {pr.total_amount ? formatCurrency(parseFloat(pr.total_amount)) : '—'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (pr) => <StatusBadge status={pr.status} />,
    },
    {
      key: 'created_at',
      header: 'Created',
      render: (pr) => <span className="text-xs text-slate-500">{formatDate(pr.created_at, 'short')}</span>,
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (pr) => (
        <div className="flex items-center justify-end gap-1.5">
          {can('inventory:write') && pr.status === 'draft' && (
            <Button size="xs" variant="outline" onClick={() => handleSubmitPR(pr)}>
              Submit
            </Button>
          )}
          {can('inventory:write') && ((pr.status as string) === 'approved' || (pr.status as string) === 'partially_received') && (
            <Button size="xs" variant="primary" onClick={() => handleOpenReceivePRModal(pr)}>
              Receive
            </Button>
          )}
        </div>
      ),
    },
  ];

  // Part Columns
  const partColumns: Column<Part>[] = [

    {
      key: 'part_no',
      header: 'Part #',
      render: (p) => (
        <div>
          <span className="font-mono text-xs font-semibold text-brand-700">{p.part_no}</span>
          <p className="font-medium text-slate-900">{p.name}</p>
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      render: (p) => {
        const cat = categories.find((c) => c.id === p.part_category);
        return <span className="text-xs text-slate-600">{cat?.name || '—'}</span>;
      },
    },
    {
      key: 'uom',
      header: 'UoM',
      render: (p) => <Badge tone="neutral">{p.unit_of_measure}</Badge>,
    },
    {
      key: 'stock',
      header: 'On Hand',
      render: (p) => {
        const bal = balances.filter((b) => b.part === p.id);
        const totalQty = bal.reduce((acc, b) => acc + parseFloat(b.quantity_on_hand || '0'), 0);
        const minLvl = parseFloat(p.min_stock_level || '0');
        const isLow = totalQty <= minLvl;
        return (
          <div className="flex items-center gap-2">
            <span className={`font-semibold text-sm ${isLow ? 'text-rose-600' : 'text-slate-900'}`}>
              {totalQty.toLocaleString()}
            </span>
            <span className="text-xs text-slate-400">/ min {minLvl}</span>
          </div>
        );
      },
    },
    {
      key: 'vendor',
      header: 'Preferred Vendor',
      render: (p) => {
        const ven = vendors.find((v) => v.id === p.preferred_vendor);
        return ven ? (
          <span className="text-xs font-medium text-slate-700">{ven.name}</span>
        ) : (
          <span className="text-slate-400 text-xs">—</span>
        );
      },
    },
    {
      key: 'status',
      header: 'Status',
      render: (p) => <StatusBadge status={p.status || 'active'} />,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Parts & Inventory"
        description="Warehouse stock locations, spare parts catalogue, inventory reorder levels, and stock movements."
        breadcrumbs={[{ label: 'Maintenance' }, { label: 'Inventory' }]}
        actions={
          <div className="flex items-center gap-2">
            {can('inventory:write') && (
              <>
                {activeTab === 'requisitions' && (
                  <Button
                    variant="primary"
                    size="sm"
                    icon={Plus}
                    onClick={() => setShowNewReqModal(true)}
                  >
                    New Requisition
                  </Button>
                )}
                {activeTab === 'purchase_requests' && (
                  <Button
                    variant="primary"
                    size="sm"
                    icon={Plus}
                    onClick={() => setShowNewPRModal(true)}
                  >
                    New Purchase Request
                  </Button>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  icon={Warehouse}
                  onClick={() => setShowNewLocation(true)}
                >
                  Add Location
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  icon={ArrowDownRight}
                  onClick={() => setShowMovement(true)}
                >
                  Post Movement
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  icon={Plus}
                  onClick={() => setShowNewPart(true)}
                >
                  New Part
                </Button>
              </>
            )}
          </div>
        }
      />

      {/* KPI Cards */}
      <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Active Parts</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-900">{summary.totalParts}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Estimated Stock Value</p>
          <p className="mt-1 font-display text-2xl font-bold text-brand-800">
            {formatCurrency(summary.inventoryValue)}
          </p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Low Stock Alerts</p>
          <p className="mt-1 font-display text-2xl font-bold text-rose-600">{summary.lowStockCount}</p>
        </Card>
        <Card className="px-4 py-3.5">
          <p className="text-xs font-medium text-slate-500">Storage Locations</p>
          <p className="mt-1 font-display text-2xl font-bold text-slate-700">{summary.totalLocations}</p>
        </Card>
      </div>

      {/* Tab Navigation */}
      <div className="mb-4 flex border-b border-slate-200">
        <button
          onClick={() => setActiveTab('catalogue')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'catalogue'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Parts Catalogue ({filteredParts.length})
        </button>
        <button
          onClick={() => setActiveTab('locations')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'locations'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Stock Locations ({locations.length})
        </button>
        <button
          onClick={() => setActiveTab('movements')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'movements'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Movements & History ({movements.length})
        </button>
        <button
          onClick={() => setActiveTab('requisitions')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'requisitions'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Requisitions ({requisitions.length})
        </button>
        <button
          onClick={() => setActiveTab('purchase_requests')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'purchase_requests'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Purchase Requests ({purchaseRequests.length})
        </button>
        <button
          onClick={() => setActiveTab('low_stock')}
          className={`border-b-2 px-4 py-2.5 text-sm font-medium ${
            activeTab === 'low_stock'
              ? 'border-brand-700 text-brand-800'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          Low Stock Alerts ({lowStockParts.length})
        </button>
      </div>


      {/* Parts Catalogue Tab */}
      {visitedTabs.has('catalogue') && (
      <div className={activeTab === 'catalogue' ? undefined : 'hidden'}>
        <Card>
          <Toolbar className="p-4">
            <SearchInput
              value={search}
              onChange={setSearch}
              placeholder="Search parts by number or name..."
              className="w-72"
            />
            <div className="w-56">
              <Select
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                options={[
                  { label: 'All Categories', value: '' },
                  ...categories.map((c) => ({ label: `${c.code} - ${c.name}`, value: c.id })),
                ]}
              />
            </div>
          </Toolbar>

          <DataTable
            columns={partColumns}
            data={filteredParts}
            keyField={(p) => p.id}
            loading={loading}
            emptyTitle="No spare parts found."
          />
        </Card>
      </div>
      )}

      {/* Stock Locations Tab */}
      {visitedTabs.has('locations') && (
      <div className={activeTab === 'locations' ? undefined : 'hidden'}>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {locations.map((loc) => {
            const locBalances = balances.filter((b) => b.stock_location === loc.id);
            const branchObj = branches.find((b) => b.id === loc.branch);
            const totalItems = locBalances.reduce(
              (acc, b) => acc + parseFloat(b.quantity_on_hand || '0'),
              0
            );

            return (
              <Card key={loc.id} className="p-5">
                <div className="flex items-start justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                    <Warehouse size={18} />
                  </div>
                  <Badge tone="brand">{branchObj?.code || 'ACTIVE'}</Badge>
                </div>
                <h3 className="mt-3 font-semibold text-slate-900">{loc.name}</h3>
                {branchObj && (
                  <p className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
                    <Building2 size={12} />
                    Branch: {branchObj.code} - {branchObj.name}
                  </p>
                )}
                <div className="mt-4 border-t border-slate-100 pt-3 flex items-center justify-between text-xs">
                  <span className="text-slate-500">Unique SKUs: {locBalances.length}</span>
                  <span className="font-semibold text-brand-900">{totalItems.toLocaleString()} units</span>
                </div>
              </Card>
            );
          })}
        </div>
      </div>
      )}

      {/* Movements Tab */}
      {visitedTabs.has('movements') && (
      <div className={activeTab === 'movements' ? undefined : 'hidden'}>
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="p-3">Movement #</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Part</th>
                  <th className="p-3">Location</th>
                  <th className="p-3">Quantity</th>
                  <th className="p-3">Unit Cost</th>
                  <th className="p-3 text-right">Total Cost</th>
                  <th className="p-3">Date</th>
                  <th className="p-3">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {movements.map((m) => {
                  const partObj = parts.find((p) => p.id === m.part);
                  const locObj = locations.find((l) => l.id === m.stock_location);
                  return (
                    <tr key={m.id} className="hover:bg-slate-50/50">
                      <td className="p-3 font-mono font-medium text-brand-700">{m.movement_no}</td>
                      <td className="p-3">
                        <Badge
                          tone={
                            m.movement_type === 'receipt'
                              ? 'success'
                              : m.movement_type === 'issue'
                              ? 'neutral'
                              : m.movement_type === 'adjustment'
                              ? 'warning'
                              : 'danger'
                          }
                        >
                          {m.movement_type}
                        </Badge>
                      </td>
                      <td className="p-3 font-medium text-slate-800">
                        {partObj ? `${partObj.part_no} - ${partObj.name}` : m.part}
                      </td>
                      <td className="p-3 text-slate-600">{locObj ? locObj.name : m.stock_location}</td>
                      <td className="p-3 font-semibold text-slate-900">{m.quantity}</td>
                      <td className="p-3 text-slate-600">{formatCurrency(parseFloat(m.unit_cost || '0'))}</td>
                      <td className="p-3 text-right font-bold text-brand-900">
                        {formatCurrency(parseFloat(m.total_cost || '0'))}
                      </td>
                      <td className="p-3 text-slate-500">{formatDate(m.moved_at, 'short')}</td>
                      <td className="p-3 text-slate-500 italic max-w-[150px] truncate">{m.reason || '—'}</td>
                    </tr>
                  );
                })}
                {movements.length === 0 && (
                  <tr>
                    <td colSpan={9} className="p-6 text-center text-slate-400">
                      No stock movements recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
      )}

      {/* Requisitions Tab */}
      {visitedTabs.has('requisitions') && (
      <div className={activeTab === 'requisitions' ? undefined : 'hidden'}>
        <Card>
          <div className="p-4 bg-slate-50/50 border-b border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span>Material and spare parts internal issue requisitions for maintenance work orders.</span>
            {can('inventory:write') && (
              <Button size="xs" variant="primary" icon={Plus} onClick={() => setShowNewReqModal(true)}>
                New Requisition
              </Button>
            )}
          </div>
          <DataTable
            columns={requisitionColumns}
            data={requisitions}
            keyField={(r) => r.id}
            loading={loading}
            emptyTitle="No requisitions recorded yet."
          />
        </Card>
      </div>
      )}

      {/* Purchase Requests Tab */}
      {visitedTabs.has('purchase_requests') && (
      <div className={activeTab === 'purchase_requests' ? undefined : 'hidden'}>
        <Card>
          <div className="p-4 bg-slate-50/50 border-b border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span>External supplier purchase requests and goods receipt recording.</span>
            {can('inventory:write') && (
              <Button size="xs" variant="primary" icon={Plus} onClick={() => setShowNewPRModal(true)}>
                New Purchase Request
              </Button>
            )}
          </div>
          <DataTable
            columns={purchaseRequestColumns}
            data={purchaseRequests}
            keyField={(pr) => pr.id}
            loading={loading}
            emptyTitle="No purchase requests recorded yet."
          />
        </Card>
      </div>
      )}

      {/* Low Stock Alerts Tab */}
      {visitedTabs.has('low_stock') && (
      <div className={activeTab === 'low_stock' ? undefined : 'hidden'}>

        <Card>
          <div className="p-4 bg-amber-50/50 border-b border-amber-100 flex items-center gap-2 text-xs text-amber-800">
            <AlertTriangle size={15} className="text-amber-600 shrink-0" />
            <span>Parts currently below threshold reorder levels across regional inventory locations.</span>
          </div>
          <DataTable
            columns={partColumns}
            data={lowStockParts}
            keyField={(p) => p.id}
            loading={loading}
            emptyTitle="All inventory items are currently above minimum threshold levels."
          />
        </Card>
      </div>
      )}

      {/* New Part Modal */}
      <Modal
        open={showNewPart}
        onClose={() => setShowNewPart(false)}
        title="Register New Part"
        subtitle="Add a catalog item for fleet maintenance spares."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewPart(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreatePart} loading={submitting}>
              Create Part
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreatePart} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Part Number / SKU" required>
              <Input
                value={partNo}
                onChange={(e) => setPartNo(e.target.value)}
                placeholder="e.g. FL-1004"
                required
              />
            </Field>
            <Field label="Category" required>
              <Select
                value={partCatId}
                onChange={(e) => setPartCatId(e.target.value)}
                options={[
                  { label: 'Select Category', value: '' },
                  ...categories.map((c) => ({ label: `${c.code} - ${c.name}`, value: c.id })),
                ]}
                required
              />
            </Field>
          </div>

          <Field label="Part Name / Description" required>
            <Input
              value={partName}
              onChange={(e) => setPartName(e.target.value)}
              placeholder="e.g. Heavy Duty Fuel Filter"
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Unit of Measure" required>
              <Input
                value={unitOfMeasure}
                onChange={(e) => setUnitOfMeasure(e.target.value)}
                placeholder="EA, LTR, SET"
                required
              />
            </Field>
            <Field label="Min Stock Alert Level">
              <Input
                type="number"
                value={minStock}
                onChange={(e) => setMinStock(e.target.value)}
                placeholder="5"
              />
            </Field>
          </div>

          <Field label="Preferred Vendor">
            <Select
              value={prefVendorId}
              onChange={(e) => setPrefVendorId(e.target.value)}
              options={[
                { label: 'Select Vendor (Optional)', value: '' },
                ...vendors.map((v) => ({ label: `${v.vendor_code} - ${v.name}`, value: v.id })),
              ]}
            />
          </Field>
        </form>
      </Modal>

      {/* New Location Modal */}
      <Modal
        open={showNewLocation}
        onClose={() => setShowNewLocation(false)}
        title="Create Stock Location"
        subtitle="Add a warehouse bin, bay, or depot parts storage location."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewLocation(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateLocation} loading={submitting}>
              Create Location
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateLocation} className="space-y-4">
          <Field label="Branch" required>
            <Select
              value={locBranchId}
              onChange={(e) => setLocBranchId(e.target.value)}
              options={[
                { label: 'Select Branch', value: '' },
                ...branches.map((b) => ({ label: `${b.code} - ${b.name}`, value: b.id })),
              ]}
              required
            />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Code" required>
              <Input
                value={locCode}
                onChange={(e) => setLocCode(e.target.value)}
                placeholder="e.g. WH-DXB-A1"
                required
              />
            </Field>
            <Field label="Name" required>
              <Input
                value={locName}
                onChange={(e) => setLocName(e.target.value)}
                placeholder="e.g. Lahore Main Bay A"
                required
              />
            </Field>
          </div>
        </form>
      </Modal>

      {/* Post Movement Modal */}
      <Modal
        open={showMovement}
        onClose={() => setShowMovement(false)}
        title="Post Stock Movement"
        subtitle="Log receipt, return, adjustment, or scrappage of inventory."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowMovement(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handlePostMovement} loading={submitting}>
              Post Movement
            </Button>
          </div>
        }
      >
        <form onSubmit={handlePostMovement} className="space-y-4">
          <Field label="Movement Type" required>
            <Select
              value={movType}
              onChange={(e) => setMovType(e.target.value as any)}
              options={[
                { label: 'Receipt (GRN / Incoming)', value: 'receipt' },
                { label: 'Issue (Used in Job)', value: 'issue' },
                { label: 'Return to Stock', value: 'return' },
                { label: 'Adjustment (Stock Audit)', value: 'adjustment' },
                { label: 'Scrap / Disposal', value: 'scrap' },
              ]}
            />
          </Field>

          <Field label="Part" required>
            <Select
              value={movPartId}
              onChange={(e) => setMovPartId(e.target.value)}
              options={[
                { label: 'Select Part', value: '' },
                ...parts.map((p) => ({ label: `${p.part_no} - ${p.name}`, value: p.id })),
              ]}
              required
            />
          </Field>

          <Field label="Stock Location" required>
            <Select
              value={movLocationId}
              onChange={(e) => setMovLocationId(e.target.value)}
              options={[
                { label: 'Select Location', value: '' },
                ...locations.map((l) => ({ label: l.name, value: l.id })),
              ]}
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Quantity" required>
              <Input
                type="number"
                step="1"
                value={movQuantity}
                onChange={(e) => setMovQuantity(e.target.value)}
                placeholder="10"
                required
              />
            </Field>
            <Field label="Unit Cost (Rs)">
              <Input
                type="number"
                step="0.01"
                value={movUnitCost}
                onChange={(e) => setMovUnitCost(e.target.value)}
                placeholder="45.00"
              />
            </Field>
          </div>

          {(movType === 'adjustment' || movType === 'scrap') && (
            <Field label="Reason" required>
              <Textarea
                value={movReason}
                onChange={(e) => setMovReason(e.target.value)}
                placeholder="Detailed reason for inventory adjustment or disposal..."
                rows={2}
                required
              />
            </Field>
          )}
        </form>
      </Modal>

      {/* New Requisition Modal */}
      <Modal
        open={showNewReqModal}
        onClose={() => setShowNewReqModal(false)}
        title="Create Material Requisition"
        subtitle="Request spare parts or materials for maintenance activities."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewReqModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateRequisition} loading={submitting}>
              Create Draft Requisition
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreateRequisition} className="space-y-4">
          <Field label="Stock Location" required>
            <Select
              value={reqLocationId}
              onChange={(e) => setReqLocationId(e.target.value)}
              options={[
                { label: 'Select Storage Location', value: '' },
                ...locations.map((l) => ({ label: l.name, value: l.id })),
              ]}
              required
            />
          </Field>

          <Field label="Requested Part" required>
            <Select
              value={reqPartId}
              onChange={(e) => setReqPartId(e.target.value)}
              options={[
                { label: 'Select Part', value: '' },
                ...parts.map((p) => ({ label: `${p.part_no} — ${p.name}`, value: p.id })),
              ]}
              required
            />
          </Field>

          <Field label="Quantity Requested" required>
            <Input
              type="number"
              min="1"
              step="1"
              value={reqQuantity}
              onChange={(e) => setReqQuantity(e.target.value)}
              placeholder="e.g. 2"
              required
            />
          </Field>

          <Field label="Usage Purpose / Notes">
            <Input
              value={reqNotes}
              onChange={(e) => setReqNotes(e.target.value)}
              placeholder="e.g. For scheduled engine filter service"
            />
          </Field>
        </form>
      </Modal>

      {/* Issue Requisition Modal */}
      <Modal
        open={showIssueModal}
        onClose={() => setShowIssueModal(false)}
        title={`Issue Requisition: ${selectedReqForIssue?.requisition_no}`}
        subtitle="Discharge stock from inventory for this approved requisition."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowIssueModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleIssueRequisition} loading={submitting}>
              Confirm Stock Issue
            </Button>
          </div>
        }
      >
        <form onSubmit={handleIssueRequisition} className="space-y-4">
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-700">
            <p className="font-semibold text-slate-900">
              Part:{' '}
              {parts.find((p) => p.id === selectedReqForIssue?.lines?.[0]?.part)?.name ||
                selectedReqForIssue?.lines?.[0]?.part}
            </p>
            <p className="mt-1 text-slate-500">
              Total Requested: {selectedReqForIssue?.lines?.[0]?.quantity_requested} · Already Issued:{' '}
              {selectedReqForIssue?.lines?.[0]?.quantity_issued || 0}
            </p>
          </div>

          <Field label="Quantity to Issue Now" required>
            <Input
              type="number"
              min="1"
              step="1"
              value={issueQty}
              onChange={(e) => setIssueQty(e.target.value)}
              required
            />
          </Field>
        </form>
      </Modal>

      {/* New Purchase Request Modal */}
      <Modal
        open={showNewPRModal}
        onClose={() => setShowNewPRModal(false)}
        title="Create Purchase Request"
        subtitle="Request purchase order for spares from an external vendor."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowNewPRModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreatePR} loading={submitting}>
              Create Draft PR
            </Button>
          </div>
        }
      >
        <form onSubmit={handleCreatePR} className="space-y-4">
          <Field label="Vendor (Optional)">
            <Select
              value={prVendorId}
              onChange={(e) => setPrVendorId(e.target.value)}
              options={[
                { label: 'Select Preferred Vendor', value: '' },
                ...vendors.map((v) => ({ label: `${v.vendor_code} — ${v.name}`, value: v.id })),
              ]}
            />
          </Field>

          <Field label="Part to Purchase" required>
            <Select
              value={prPartId}
              onChange={(e) => setPrPartId(e.target.value)}
              options={[
                { label: 'Select Part', value: '' },
                ...parts.map((p) => ({ label: `${p.part_no} — ${p.name}`, value: p.id })),
              ]}
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Quantity" required>
              <Input
                type="number"
                min="1"
                step="1"
                value={prQuantity}
                onChange={(e) => setPrQuantity(e.target.value)}
                placeholder="10"
                required
              />
            </Field>
            <Field label="Estimated Unit Cost (Rs)">
              <Input
                type="number"
                step="0.01"
                min="0"
                value={prUnitCost}
                onChange={(e) => setPrUnitCost(e.target.value)}
                placeholder="150.00"
              />
            </Field>
          </div>

          <Field label="Notes / Supplier Quotation Ref">
            <Input
              value={prNotes}
              onChange={(e) => setPrNotes(e.target.value)}
              placeholder="e.g. Quotation Q-8821 from Al Naboodah"
            />
          </Field>
        </form>
      </Modal>

      {/* Receive Purchase Request Modal */}
      <Modal
        open={showReceivePRModal}
        onClose={() => setShowReceivePRModal(false)}
        title={`Receive Goods: ${selectedPRForReceive?.pr_no}`}
        subtitle="Log physical receipt of parts into warehouse stock."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setShowReceivePRModal(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleReceivePR} loading={submitting}>
              Confirm Goods Receipt
            </Button>
          </div>
        }
      >
        <form onSubmit={handleReceivePR} className="space-y-4">
          <Field label="Receiving Stock Location" required>
            <Select
              value={recvLocationId}
              onChange={(e) => setRecvLocationId(e.target.value)}
              options={[
                { label: 'Select Receiving Location', value: '' },
                ...locations.map((l) => ({ label: l.name, value: l.id })),
              ]}
              required
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Quantity Received" required>
              <Input
                type="number"
                min="1"
                step="1"
                value={recvQty}
                onChange={(e) => setRecvQty(e.target.value)}
                required
              />
            </Field>
            <Field label="Actual Unit Cost (Rs)">
              <Input
                type="number"
                step="0.01"
                min="0"
                value={recvUnitCost}
                onChange={(e) => setRecvUnitCost(e.target.value)}
              />
            </Field>
          </div>
        </form>
      </Modal>
    </div>

  );
}
