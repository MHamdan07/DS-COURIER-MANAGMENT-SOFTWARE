import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { supabase } from './supabase';
import { api, ApiError } from './apiClient';
import { loadGlobalSettings, DEFAULT_SETTINGS, setAppSettings } from './settings';

export type Permission =
  | 'platform:read'
  | 'platform:write'
  | 'users:read'
  | 'users:write'
  | 'audit:read'
  | 'approvals:read'
  | 'approvals:write'
  | 'approvals:self_override'
  | 'integrations:read'
  | 'integrations:write'
  | 'fleet:read'
  | 'fleet:write'
  | 'drivers:read'
  | 'drivers:write'
  | 'vehicles:update_odometer'
  | 'customers:read'
  | 'customers:write'
  | 'customers:create'
  | 'customers:finance_fields'
  | 'locations:read'
  | 'locations:write'
  | 'vendors:read'
  | 'vendors:write'
  | 'documents:read'
  | 'documents:write'
  | 'rrr:read'
  | 'rrr:write'
  | 'jobs:read'
  | 'jobs:write'
  | 'dispatch:write'
  | 'trips:read'
  | 'trips:write'
  | 'trips:verify'
  | 'trips:override'
  | 'exceptions:read'
  | 'exceptions:write'
  | 'tracking:read'
  | 'tracking:write'
  | 'maintenance:read'
  | 'maintenance:write'
  | 'inventory:read'
  | 'inventory:write'
  | 'inventory:adjust'
  | 'parts:issue'
  | 'tyres:read'
  | 'tyres:write'
  | 'tyres:manage'
  | 'assets:read'
  | 'assets:write'
  | 'fuel:read'
  | 'fuel:write'
  | 'fuel:create'
  | 'expenses:read'
  | 'expenses:write'
  | 'expenses:reconcile'
  | 'trip_expenses:create'
  | 'advances:write'
  | 'advances:issue'
  | 'incentives:write'
  | 'cost_allocation:execute'
  | 'costs:allocate'
  | 'billing:read'
  | 'billing:write'
  | 'rates:read'
  | 'rates:write'
  | 'contracts:read'
  | 'contracts:write'
  | 'contracts:create'
  | 'ratecards:create'
  | 'ratecards:activate'
  | 'notes:write'
  | 'finance:read'
  | 'finance:write'
  | 'finance:configure'
  | 'finance:post'
  | 'finance:close_period'
  | 'analytics:read'
  | 'analytics:executive'
  | 'analytics:configure'
  | 'reports:read'
  | 'reports:export'
  | 'dashboards:read'
  | 'dashboards:customize'
  | 'crm:read'
  | 'crm:write'
  | 'crm:convert'
  | 'crm:manage_all'
  | 'crm:reports'
  | 'tax:manage'
  | 'platform:modules'
  | 'courier:read'
  | 'courier:book'
  | 'courier:scan'
  | 'courier:dispatch'
  | 'courier:deliver'
  | 'cod:read'
  | 'cod:collect'
  | 'cod:remit'
  | 'merchant:portal'
  | (string & {});


export interface Company {
  id: string;
  code: string;
  name: string;
  legal_name?: string;
  tax_registration_no?: string;
  ntn?: string;
  strn?: string;
  currency_code?: string;
  base_currency?: string;
  bank_name?: string;
  bank_account_title?: string;
  bank_account_no?: string;
  bank_iban?: string;
}

export interface Branch {
  id: string;
  code: string;
  name: string;
  company_id: string;
}

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  role: string;
  roles: string[];
  permissions: string[];
  companies: Company[];
  branches: Branch[];
  status: string;
  department?: string | null;
  phone?: string | null;
  crm_enabled?: boolean;
  must_change_password?: boolean;
}

interface UserProfileMeResponse {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  status: string;
  must_change_password?: boolean;
  department: string | null;
  roles: string[];
  permissions: string[];
  companies: Company[];
  branches: Branch[];
  settings?: {
    currency_code?: string;
    timezone?: string;
    date_format?: string;
    crm_enabled?: boolean;
  };
}

interface AuthContextValue {
  user: AuthUser | null;
  roles: string[];
  companies: Company[];
  currentCompany: Company | null;
  loading: boolean;
  isCrmEnabled: boolean;
  login: (email: string, password: string) => Promise<AuthUser | null>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  can: (permissionCode: Permission, branchId?: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function areArraysEqual(a?: string[], b?: string[]): boolean {
  if (a === b) return true;
  if (!a || !b) return false;
  if (a.length !== b.length) return false;
  const sortedA = [...a].sort();
  const sortedB = [...b].sort();
  return sortedA.every((val, idx) => val === sortedB[idx]);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const userRef = useRef<AuthUser | null>(null);

  const fetchProfile = useCallback(async (throwOnError = false): Promise<AuthUser | null> => {
    try {
      const data = await api.get<UserProfileMeResponse>('/platform/me/');

      if (!data || (data.status !== 'active' && !data.must_change_password)) {
        await supabase.auth.signOut().catch(() => {});
        userRef.current = null;
        setUser(null);
        setAppSettings(DEFAULT_SETTINGS);
        if (throwOnError) {
          throw new ApiError(
            403,
            'Your account is inactive or not registered in the system. Contact your administrator.',
            'PERMISSION_DENIED',
          );
        }
        return null;
      }

      const primaryRole = data.roles[0] ?? 'user';
      const prev = userRef.current;
      const isUnchanged =
        Boolean(prev) &&
        prev?.id === data.id &&
        prev?.email === data.email &&
        prev?.status === data.status &&
        prev?.must_change_password === Boolean(data.must_change_password) &&
        prev?.role === primaryRole &&
        prev?.name === (data.full_name || data.email.split('@')[0]) &&
        areArraysEqual(prev?.roles, data.roles) &&
        areArraysEqual(prev?.permissions, data.permissions) &&
        JSON.stringify(prev?.companies) === JSON.stringify(data.companies || []) &&
        JSON.stringify(prev?.branches) === JSON.stringify(data.branches || []) &&
        prev?.crm_enabled === Boolean(data.settings?.crm_enabled);

      if (isUnchanged && prev) {
        return prev;
      }

      const authUser: AuthUser = {
        id: data.id,
        name: data.full_name || data.email.split('@')[0],
        email: data.email,
        role: primaryRole,
        roles: data.roles,
        permissions: data.permissions,
        companies: data.companies || [],
        branches: data.branches || [],
        status: data.status,
        department: data.department,
        phone: data.phone,
        crm_enabled: Boolean(data.settings?.crm_enabled),
        must_change_password: Boolean(data.must_change_password),
      };

      userRef.current = authUser;
      setUser(authUser);

      // Load formatting settings once authenticated (from /me first, /settings as fallback)
      void loadGlobalSettings(data.permissions, data.settings);

      return authUser;
    } catch (err) {
      const status = (err as ApiError)?.status;
      if (status === 401 || status === 403) {
        await supabase.auth.signOut().catch(() => {});
        userRef.current = null;
        setUser(null);
        setAppSettings(DEFAULT_SETTINGS);
      }
      if (throwOnError) {
        throw err;
      }
      return null;
    }
  }, []);

  const refresh = useCallback(async () => {
    if (!userRef.current) {
      setLoading(true);
    }
    try {
      const { data } = await supabase.auth.getSession();
      if (!data.session) {
        userRef.current = null;
        setUser(null);
        setAppSettings(DEFAULT_SETTINGS);
        return;
      }
      const profile = await fetchProfile();
      userRef.current = profile;
    } finally {
      setLoading(false);
    }
  }, [fetchProfile]);

  useEffect(() => {
    // Initial session restore
    void refresh();

    // Subscribe to auth state changes
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange(async (event, session) => {
      if (event === 'SIGNED_OUT' || !session) {
        userRef.current = null;
        setUser(null);
        setAppSettings(DEFAULT_SETTINGS);
        setLoading(false);
      } else if (event === 'SIGNED_IN') {
        // Only reload profile if user changed or not yet loaded
        if (!userRef.current || userRef.current.id !== session.user.id) {
          const profile = await fetchProfile();
          userRef.current = profile;
          setLoading(false);
        }
      } else if (event === 'TOKEN_REFRESHED') {
        // TOKEN_REFRESHED must only update the token silently, without reloading the profile
        // or changing the global loading state (Supabase client updates session internally).
      }
    });

    return () => {
      subscription.unsubscribe();
    };
  }, [refresh, fetchProfile]);

  const login = useCallback(
    async (email: string, password: string) => {
      const { data, error } = await supabase.auth.signInWithPassword({
        email,
        password,
      });

      if (error) {
        throw new ApiError(400, error.message, 'AUTH_ERROR');
      }

      if (!data.session) {
        throw new ApiError(400, 'Could not establish session. Please try again.', 'AUTH_ERROR');
      }

      const profile = await fetchProfile(true);
      if (!profile) {
        throw new ApiError(
          403,
          'Your account is inactive or not registered in the system. Contact your administrator.',
          'PERMISSION_DENIED',
        );
      }
      return profile;
    },
    [fetchProfile],
  );

  const logout = useCallback(async () => {
    try {
      await supabase.auth.signOut();
    } finally {
      setUser(null);
      setAppSettings(DEFAULT_SETTINGS);
    }
  }, []);

const LEGACY_PERMISSION_MAP: Record<string, string> = {
  'rrr:view': 'rrr:read',
  'rrr:create': 'rrr:write',
  // Note: rrr:approve intentionally omitted / not mapped to approvals:write
  'jobs:view': 'jobs:read',
  'jobs:manage': 'jobs:write',
  'dispatch:view': 'trips:read',
  'dispatch:manage': 'dispatch:write',
  'trips:view': 'trips:read',
  'trips:manage': 'trips:write',
  'fleet:view': 'fleet:read',
  'fleet:manage': 'fleet:write',
  'maintenance:view': 'maintenance:read',
  'maintenance:manage': 'maintenance:write',
  'finance:view': 'finance:read',
  'finance:manage': 'finance:write',
  'analytics:view': 'analytics:read',
  'alerts:view': 'platform:read',
  'users:manage': 'users:write',
  'settings:manage': 'platform:write',
  'audit:view': 'audit:read',
};

  const can = useCallback(
    (permissionCode: Permission, branchId?: string): boolean => {
      if (!user) return false;

      // CRM permissions require CRM_ENABLED to be true (even for super admin)
      const isCrmPermission = permissionCode.startsWith('crm:') || permissionCode.startsWith('leads:');
      if (isCrmPermission && !user.crm_enabled) {
        return false;
      }

      // Super admin has all permissions
      if (user.roles.includes('super_admin')) return true;

      // Resolve legacy permission codes
      const resolvedCode = LEGACY_PERMISSION_MAP[permissionCode] ?? permissionCode;

      // Check if permission exists in user permissions (including aliases)
      let hasPerm = user.permissions.includes(resolvedCode);
      if (!hasPerm) {
        if (resolvedCode === 'costs:allocate' && user.permissions.includes('cost_allocation:execute')) {
          hasPerm = true;
        } else if (resolvedCode === 'cost_allocation:execute' && user.permissions.includes('costs:allocate')) {
          hasPerm = true;
        }
      }
      if (!hasPerm) return false;

      // Branch-scoped check if requested
      if (branchId) {
        // If user has specific branch assignments, must match
        if (user.branches.length > 0) {
          return user.branches.some((b) => b.id === branchId);
        }
      }

      return true;
    },
    [user],
  );

  const roles = useMemo(() => user?.roles ?? [], [user]);
  const companies = useMemo(() => user?.companies ?? [], [user]);
  const currentCompany = useMemo(() => user?.companies[0] ?? null, [user]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      roles,
      companies,
      currentCompany,
      loading,
      isCrmEnabled: Boolean(user?.crm_enabled),
      login,
      logout,
      refresh,
      can,
    }),
    [user, roles, companies, currentCompany, loading, login, logout, refresh, can],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
