import { useEffect, useState } from 'react';
import { api } from './apiClient';
import { useAuth, type Branch } from './auth';
import { extractResults } from './masterdataApi';

interface PlatformBranch {
  id: string;
  name: string;
  code: string;
  company_id?: string;
  is_head_office?: boolean;
  is_active?: boolean;
}

/** Resolve the branch list for forms.
 *
 * Strategy:
 * 1. If user.branches is non-empty, use it directly (normal role-scoped users).
 * 2. If user.branches is empty (super_admin / null-branch assignment), fetch
 *    all active branches for the user's company from /platform/branches/.
 *
 * Pre-selection:
 * - 1 branch → select it automatically.
 * - Multiple → prefer the head-office branch, else the first.
 * The caller may still override the selection.
 */
export function useBranches(companyId?: string) {
  const { user } = useAuth();
  const [branches, setBranches] = useState<Branch[]>([]);
  const [loading, setLoading] = useState(false);
  const [defaultBranchId, setDefaultBranchId] = useState('');

  useEffect(() => {
    if (!user) return;

    const userBranches = user.branches || [];

    if (userBranches.length > 0) {
      // Filter to the selected company when possible
      const filtered = companyId
        ? userBranches.filter((b) => !b.company_id || b.company_id === companyId)
        : userBranches;
      const resolved = filtered.length > 0 ? filtered : userBranches;
      setBranches(resolved);
      setDefaultBranchId(resolved[0]?.id || '');
      return;
    }

    // Super-admin path: load from API
    const cid = companyId || user.companies?.[0]?.id;
    if (!cid) return;

    setLoading(true);
    api
      .get<{ results?: PlatformBranch[]; count?: number } | PlatformBranch[]>(
        '/platform/branches/',
        { company: cid, page_size: 200 } as any,
      )
      .then((res) => {
        const all = extractResults(res as any) as PlatformBranch[];
        const active = all.filter((b) => b.is_active !== false);
        const asBranches: Branch[] = active.map((b) => ({
          id: b.id,
          name: b.name,
          code: b.code,
          company_id: b.company_id || cid,
        }));
        setBranches(asBranches);
        // Pick head-office or first
        const hq = asBranches.find((b) => (b as any).is_head_office);
        setDefaultBranchId(hq?.id || asBranches[0]?.id || '');
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [user, companyId]);

  return { branches, loading, defaultBranchId };
}
