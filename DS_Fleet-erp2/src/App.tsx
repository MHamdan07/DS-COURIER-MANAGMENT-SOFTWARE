import { Suspense, useEffect, useRef } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { ToastProvider } from '@/components/ui/Toast';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { AuthProvider, useAuth } from '@/lib/auth';
import { ProtectedRoute } from '@/app/ProtectedRoute';
import { lazyWithRetry } from '@/lib/lazyWithRetry';

function RootRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  return <Navigate to={user ? "/app" : "/login"} replace />;
}

const LoginPage = lazyWithRetry(() => import('@/pages/auth/LoginPage'), 'LoginPage');
const SetPasswordPage = lazyWithRetry(() => import('@/pages/auth/SetPasswordPage'), 'SetPasswordPage');

const Dashboard = lazyWithRetry(() => import('@/pages/dashboard/Dashboard'), 'Dashboard');
const CustomerList = lazyWithRetry(() => import('@/pages/customers/CustomerList'), 'CustomerList');
const CustomerDetail = lazyWithRetry(() => import('@/pages/customers/CustomerDetail'), 'CustomerDetail');
const CrmDashboardPage = lazyWithRetry(() => import('@/pages/crm/CrmDashboardPage'), 'CrmDashboardPage');
const LeadsPage = lazyWithRetry(() => import('@/pages/crm/LeadsPage'), 'LeadsPage');
const LeadDetailPage = lazyWithRetry(() => import('@/pages/crm/LeadDetailPage'), 'LeadDetailPage');
const PipelinePage = lazyWithRetry(() => import('@/pages/crm/PipelinePage'), 'PipelinePage');
const FollowupsPage = lazyWithRetry(() => import('@/pages/crm/FollowupsPage'), 'FollowupsPage');
const Customer360View = lazyWithRetry(() => import('@/pages/crm/Customer360Page'), 'Customer360View');
const LocationsRoutesPage = lazyWithRetry(() => import('@/pages/locations/LocationsRoutesPage'), 'LocationsRoutesPage');
const VendorList = lazyWithRetry(() => import('@/pages/vendors/VendorList'), 'VendorList');
const VehicleList = lazyWithRetry(() => import('@/pages/fleet/VehicleList'), 'VehicleList');
const VehicleDetail = lazyWithRetry(() => import('@/pages/fleet/VehicleDetail'), 'VehicleDetail');
const DriverList = lazyWithRetry(() => import('@/pages/fleet/DriverList'), 'DriverList');
const DriverDetail = lazyWithRetry(() => import('@/pages/fleet/DriverDetail'), 'DriverDetail');

const AlertsPage = lazyWithRetry(() => import('@/pages/alerts/AlertsPage'), 'AlertsPage');
const UsersPage = lazyWithRetry(() => import('@/pages/admin/UsersPage'), 'UsersPage');
const SettingsPage = lazyWithRetry(() => import('@/pages/admin/SettingsPage'), 'SettingsPage');
const AuditTrailPage = lazyWithRetry(() => import('@/pages/admin/AuditTrailPage'), 'AuditTrailPage');
const ApprovalsPage = lazyWithRetry(() => import('@/pages/approvals/ApprovalsPage'), 'ApprovalsPage');
const RrrList = lazyWithRetry(() => import('@/pages/rrr/RrrList'), 'RrrList');
const RrrDetail = lazyWithRetry(() => import('@/pages/rrr/RrrDetail'), 'RrrDetail');
const RrrForm = lazyWithRetry(() => import('@/pages/rrr/RrrForm'), 'RrrForm');
const JobsPage = lazyWithRetry(() => import('@/pages/jobs/JobsPage'), 'JobsPage');
const DispatchCenter = lazyWithRetry(() => import('@/pages/dispatch/DispatchCenter'), 'DispatchCenter');
const TripList = lazyWithRetry(() => import('@/pages/trips/TripList'), 'TripList');
const TripSheet = lazyWithRetry(() => import('@/pages/trips/TripSheet'), 'TripSheet');
const ExceptionsPage = lazyWithRetry(() => import('@/pages/exceptions/ExceptionsPage'), 'ExceptionsPage');
const FuelPage = lazyWithRetry(() => import('@/pages/finance/FuelPage'), 'FuelPage');
const ExpensesPage = lazyWithRetry(() => import('@/pages/finance/ExpensesPage'), 'ExpensesPage');
const CostAllocationPage = lazyWithRetry(() => import('@/pages/finance/CostAllocationPage'), 'CostAllocationPage');
const BillingPage = lazyWithRetry(() => import('@/pages/finance/BillingPage'), 'BillingPage');
const InvoicesPage = lazyWithRetry(() => import('@/pages/finance/InvoicesPage'), 'InvoicesPage');
const InvoiceDetailPage = lazyWithRetry(() => import('@/pages/finance/InvoiceDetailPage'), 'InvoiceDetailPage');
const GeneralLedgerPage = lazyWithRetry(() => import('@/pages/finance/GeneralLedgerPage'), 'GeneralLedgerPage');
const PostingsPage = lazyWithRetry(() => import('@/pages/finance/PostingsPage'), 'PostingsPage');
const BalancesPage = lazyWithRetry(() => import('@/pages/finance/BalancesPage'), 'BalancesPage');
const MaintenancePage = lazyWithRetry(() => import('@/pages/maintenance/MaintenancePage'), 'MaintenancePage');
const WorkshopsPage = lazyWithRetry(() => import('@/pages/maintenance/WorkshopsPage'), 'WorkshopsPage');
const PartsPage = lazyWithRetry(() => import('@/pages/maintenance/PartsPage'), 'PartsPage');
const TyresPage = lazyWithRetry(() => import('@/pages/maintenance/TyresPage'), 'TyresPage');
const TrackingPage = lazyWithRetry(() => import('@/pages/fleet/TrackingPage'), 'TrackingPage');
const VehiclePnlPage = lazyWithRetry(() => import('@/pages/finance/VehiclePnlPage'), 'VehiclePnlPage');
const ReportsPage = lazyWithRetry(() => import('@/pages/reports/ReportsPage'), 'ReportsPage');
const AnalyticsPage = lazyWithRetry(() => import('@/pages/analytics/AnalyticsPage'), 'AnalyticsPage');
const DailyDigestPage = lazyWithRetry(() => import('@/pages/digest/DailyDigestPage'), 'DailyDigestPage');
const ParcelBookingPage = lazyWithRetry(() => import('@/pages/courier/ParcelBookingPage'), 'ParcelBookingPage');
const ParcelListPage = lazyWithRetry(() => import('@/pages/courier/ParcelListPage'), 'ParcelListPage');
const MerchantDashboardPage = lazyWithRetry(() => import('@/pages/merchant/MerchantDashboardPage'), 'MerchantDashboardPage');
const BulkUploadPage = lazyWithRetry(() => import('@/pages/merchant/BulkUploadPage'), 'BulkUploadPage');
const MerchantShipmentsPage = lazyWithRetry(() => import('@/pages/merchant/MerchantShipmentsPage'), 'MerchantShipmentsPage');
const MerchantCodPage = lazyWithRetry(() => import('@/pages/merchant/MerchantCodPage'), 'MerchantCodPage');
const BaggingPage = lazyWithRetry(() => import('@/pages/hub/BaggingPage').then(m => ({ default: m.BaggingPage })), 'BaggingPage');
const ManifestPage = lazyWithRetry(() => import('@/pages/hub/ManifestPage').then(m => ({ default: m.ManifestPage })), 'ManifestPage');
const RunsheetDispatchPage = lazyWithRetry(() => import('@/pages/courier/RunsheetDispatchPage').then(m => ({ default: m.RunsheetDispatchPage })), 'RunsheetDispatchPage');
const RiderDeliverySheet = lazyWithRetry(() => import('@/pages/rider/RiderDeliverySheet').then(m => ({ default: m.RiderDeliverySheet })), 'RiderDeliverySheet');
const CashierSettlementPage = lazyWithRetry(() => import('@/pages/cod/CashierSettlementPage').then(m => ({ default: m.CashierSettlementPage })), 'CashierSettlementPage');
const MerchantPayoutsPage = lazyWithRetry(() => import('@/pages/cod/MerchantPayoutsPage').then(m => ({ default: m.MerchantPayoutsPage })), 'MerchantPayoutsPage');
const PublicTrackingPage = lazyWithRetry(() => import('@/pages/public/PublicTrackingPage').then(m => ({ default: m.PublicTrackingPage })), 'PublicTrackingPage');
const CourierAnalyticsPage = lazyWithRetry(() => import('@/pages/reports/CourierAnalyticsPage').then(m => ({ default: m.CourierAnalyticsPage })), 'CourierAnalyticsPage');
const ComingSoon = lazyWithRetry(() => import('@/pages/ComingSoon'), 'ComingSoon');

const FOCUS_SYNC_THROTTLE_MS = 5 * 60 * 1000; // 5 minutes

function PermissionSync() {
  const location = useLocation();
  const { refresh, user } = useAuth();
  const lastRefreshRef = useRef(0);
  const lastFocusRefreshRef = useRef(0);

  useEffect(() => {
    if (!user) return;
    const now = Date.now();
    if (now - lastRefreshRef.current > 1000) {
      lastRefreshRef.current = now;
      void refresh();
    }
  }, [location.pathname, user, refresh]);

  useEffect(() => {
    const handleFocus = () => {
      if (!user) return;
      const now = Date.now();
      if (now - lastFocusRefreshRef.current > FOCUS_SYNC_THROTTLE_MS) {
        lastFocusRefreshRef.current = now;
        void refresh();
      }
    };
    window.addEventListener('focus', handleFocus);
    return () => window.removeEventListener('focus', handleFocus);
  }, [user, refresh]);

  return null;
}

function PageLoaderFallback() {
  return (
    <div className="p-6">
      <TableSkeleton columns={5} rows={6} />
    </div>
  );
}

function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <PermissionSync />
          <Suspense fallback={<PageLoaderFallback />}>
            <Routes>
              {/* ---------- Entrypoint & Authentication ---------- */}
              <Route path="/" element={<RootRedirect />} />
              <Route path="login" element={<LoginPage />} />
              <Route path="set-password" element={<SetPasswordPage />} />
              <Route path="track" element={<PublicTrackingPage />} />
              <Route path="track/:trackingNumber" element={<PublicTrackingPage />} />

              {/* ---------- Authenticated application ---------- */}
              <Route path="app" element={<ProtectedRoute />}>
                <Route element={<AppShell />}>
                  <Route index element={<Dashboard />} />

                  {/* Approvals */}
                  <Route path="approvals" element={<ProtectedRoute permission="approvals:read" />}>
                    <Route index element={<ApprovalsPage />} />
                  </Route>

                  {/* CRM */}
                  <Route path="crm" element={<ProtectedRoute permission="crm:read" />}>
                    <Route index element={<CrmDashboardPage />} />
                    <Route path="leads" element={<LeadsPage />} />
                    <Route path="leads/:id" element={<LeadDetailPage />} />
                    <Route path="pipeline" element={<PipelinePage />} />
                    <Route path="followups" element={<FollowupsPage />} />
                  </Route>

                  {/* Courier Operations */}
                  <Route path="courier">
                    <Route
                      path="parcels"
                      element={
                        <ProtectedRoute permission="courier:read">
                          <ParcelListPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="parcels/book"
                      element={
                        <ProtectedRoute permission="courier:book">
                          <ParcelBookingPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="inbound"
                      element={
                        <ProtectedRoute permission="courier:scan">
                          <BaggingPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="bagging"
                      element={
                        <ProtectedRoute permission="courier:dispatch">
                          <BaggingPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="manifests"
                      element={
                        <ProtectedRoute permission="courier:dispatch">
                          <ManifestPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="runsheets"
                      element={
                        <ProtectedRoute permission="courier:deliver">
                          <RunsheetDispatchPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="analytics"
                      element={
                        <ProtectedRoute permission="analytics:read">
                          <CourierAnalyticsPage />
                        </ProtectedRoute>
                      }
                    />
                  </Route>

                  {/* Mobile Rider PWA */}
                  <Route path="rider">
                    <Route
                      index
                      element={
                        <ProtectedRoute permission="courier:deliver">
                          <RiderDeliverySheet />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="sheet"
                      element={
                        <ProtectedRoute permission="courier:deliver">
                          <RiderDeliverySheet />
                        </ProtectedRoute>
                      }
                    />
                  </Route>

                  {/* COD & Settlements */}
                  <Route path="cod">
                    <Route
                      path="cashier"
                      element={
                        <ProtectedRoute permission="cod:collect">
                          <CashierSettlementPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="payouts"
                      element={
                        <ProtectedRoute permission="cod:remit">
                          <MerchantPayoutsPage />
                        </ProtectedRoute>
                      }
                    />
                  </Route>

                  {/* Hub Operations & Manifests */}
                  <Route path="hub">
                    <Route
                      path="bagging"
                      element={
                        <ProtectedRoute permission="hub:read">
                          <BaggingPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="manifests"
                      element={
                        <ProtectedRoute permission="manifest:read">
                          <ManifestPage />
                        </ProtectedRoute>
                      }
                    />
                  </Route>

                  {/* Merchant Portal */}
                  <Route path="merchant">
                    <Route
                      index
                      element={
                        <ProtectedRoute permission="merchant:portal">
                          <MerchantDashboardPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="bulk-upload"
                      element={
                        <ProtectedRoute permission="merchant:portal">
                          <BulkUploadPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="shipments"
                      element={
                        <ProtectedRoute permission="merchant:portal">
                          <MerchantShipmentsPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="cod"
                      element={
                        <ProtectedRoute permission="merchant:portal">
                          <MerchantCodPage />
                        </ProtectedRoute>
                      }
                    />
                  </Route>

                  {/* Customers */}
                  <Route path="customers" element={<ProtectedRoute permission="customers:read" />}>
                    <Route index element={<CustomerList />} />
                    <Route path=":id" element={<CustomerDetail />} />
                    <Route path=":id/360" element={<ProtectedRoute permission="crm:read"><Customer360View /></ProtectedRoute>} />
                  </Route>

                  {/* Locations & Routes */}
                  <Route path="locations" element={<ProtectedRoute permission="locations:read" />}>
                    <Route index element={<LocationsRoutesPage />} />
                  </Route>

                  {/* Vendors */}
                  <Route path="vendors" element={<ProtectedRoute permission="vendors:read" />}>
                    <Route index element={<VendorList />} />
                  </Route>

                  {/* Operations */}
                  <Route path="rrr" element={<ProtectedRoute permission="rrr:read" />}>
                    <Route index element={<RrrList />} />
                    <Route element={<ProtectedRoute permission="rrr:write" />}>
                      <Route path="new" element={<RrrForm />} />
                      <Route path=":id/edit" element={<RrrForm />} />
                    </Route>
                    <Route path=":id" element={<RrrDetail />} />
                  </Route>

                  <Route path="jobs" element={<ProtectedRoute permission="jobs:read" />}>
                    <Route index element={<JobsPage />} />
                  </Route>
                  <Route path="dispatch" element={<ProtectedRoute permission="dispatch:write" />}>
                    <Route index element={<DispatchCenter />} />
                  </Route>
                  <Route path="trips" element={<ProtectedRoute permission="trips:read" />}>
                    <Route index element={<TripList />} />
                    <Route path=":id" element={<TripSheet />} />
                  </Route>
                  <Route path="exceptions" element={<ProtectedRoute permission="exceptions:read" />}>
                    <Route index element={<ExceptionsPage />} />
                  </Route>

                  {/* Fleet */}
                  <Route path="fleet">
                    <Route path="vehicles" element={<ProtectedRoute permission="fleet:read"><VehicleList /></ProtectedRoute>} />
                    <Route path="vehicles/:id" element={<ProtectedRoute permission="fleet:read"><VehicleDetail /></ProtectedRoute>} />
                    <Route path="drivers" element={<ProtectedRoute permission="drivers:read"><DriverList /></ProtectedRoute>} />
                    <Route path="drivers/:id" element={<ProtectedRoute permission="drivers:read"><DriverDetail /></ProtectedRoute>} />
                    <Route path="tracking" element={<ProtectedRoute permission="tracking:read"><TrackingPage /></ProtectedRoute>} />
                    <Route path="geofences" element={<ProtectedRoute permission="tracking:read"><TrackingPage /></ProtectedRoute>} />
                  </Route>

                  {/* Maintenance */}
                  <Route path="maintenance" element={<ProtectedRoute permission="maintenance:read" />}>
                    <Route index element={<MaintenancePage />} />
                    <Route path="workshops" element={<WorkshopsPage />} />
                    <Route path="parts" element={<PartsPage />} />
                    <Route path="tyres" element={<TyresPage />} />
                  </Route>

                  {/* Finance */}
                  <Route path="finance">
                    <Route
                      path="expenses"
                      element={
                        <ProtectedRoute permission="expenses:read">
                          <ExpensesPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="fuel"
                      element={
                        <ProtectedRoute permission="fuel:read">
                          <FuelPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="allocations"
                      element={
                        <ProtectedRoute permission="costs:allocate">
                          <CostAllocationPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="billing"
                      element={
                        <ProtectedRoute permission="billing:read">
                          <BillingPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="invoices"
                      element={
                        <ProtectedRoute permission="billing:read">
                          <InvoicesPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="invoices/:id"
                      element={
                        <ProtectedRoute permission="billing:read">
                          <InvoiceDetailPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="general-ledger"
                      element={
                        <ProtectedRoute permission="finance:read">
                          <GeneralLedgerPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="postings"
                      element={
                        <ProtectedRoute permission="finance:read">
                          <PostingsPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="balances"
                      element={
                        <ProtectedRoute permission="finance:read">
                          <BalancesPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="vehicle-pnl"
                      element={
                        <ProtectedRoute permission="finance:read">
                          <VehiclePnlPage />
                        </ProtectedRoute>
                      }
                    />
                  </Route>

                  {/* Analytics & Reports */}
                  <Route path="reports" element={<ProtectedRoute permission="analytics:read" />}>
                    <Route index element={<ReportsPage />} />
                  </Route>
                  <Route path="analytics" element={<ProtectedRoute permission="analytics:read" />}>
                    <Route index element={<AnalyticsPage />} />
                  </Route>
                  <Route path="alerts" element={<AlertsPage />} />

                  {/* Monitoring */}
                  <Route path="monitoring/digest" element={<DailyDigestPage />} />

                  {/* Admin */}
                  <Route element={<ProtectedRoute permission="users:read" />}>
                    <Route path="admin/users" element={<UsersPage />} />
                  </Route>
                  <Route
                    path="admin/settings"
                    element={
                      <ProtectedRoute permission="platform:read">
                        <SettingsPage />
                      </ProtectedRoute>
                    }
                  />
                  <Route element={<ProtectedRoute permission="audit:read" />}>
                    <Route path="admin/audit" element={<AuditTrailPage />} />
                  </Route>

                  <Route path="*" element={<ComingSoon title="Page Not Found" />} />
                </Route>
              </Route>

              {/* Legacy deep links that used to live at the root now sit under /app */}
              <Route path="dashboard" element={<Navigate to="/app" replace />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}

export default App;
