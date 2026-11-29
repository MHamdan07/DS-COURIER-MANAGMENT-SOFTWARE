import { useEffect, useRef, useCallback } from 'react';

export interface UseAutoRefreshOptions {
  /** Refresh callback to invoke when triggered */
  onRefresh: () => void | Promise<void>;
  /** Polling interval in milliseconds. If omitted, no periodic polling runs. E.g. 45000 for 45s */
  intervalMs?: number;
  /** Whether polling should be paused (e.g. modal/form open, active editing) */
  isPaused?: boolean;
  /** Whether to trigger refetch when window focus or tab visibility returns. Defaults to true. */
  refreshOnFocus?: boolean;
}

/**
 * Lightweight auto-refresh hook (#smoke_fix_2026-10-15 Item 2):
 * - Refetches on window focus or tab becoming visible (document.visibilityState === 'visible')
 * - Background polling every 30-60s on critical operational pages
 * - Pauses polling when modal/form is open (never resets or remounts open forms)
 * - Returns a `triggerRefresh` callback to immediately refresh after user's own action
 */
export function useAutoRefresh({
  onRefresh,
  intervalMs,
  isPaused = false,
  refreshOnFocus = true,
}: UseAutoRefreshOptions) {
  const onRefreshRef = useRef(onRefresh);
  onRefreshRef.current = onRefresh;

  const isPausedRef = useRef(isPaused);
  isPausedRef.current = isPaused;

  const lastExecutionTimeRef = useRef<number>(Date.now());

  // Safe executor that respects pause state and debounces rapid consecutive triggers
  const executeRefresh = useCallback(() => {
    if (isPausedRef.current) return;
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    lastExecutionTimeRef.current = Date.now();
    try {
      void onRefreshRef.current();
    } catch (err) {
      console.error('[useAutoRefresh] Error during refresh execution:', err);
    }
  }, []);

  // 1. Refetch on window focus / tab becoming visible
  useEffect(() => {
    if (!refreshOnFocus) return;

    const handleFocus = () => {
      // Throttle focus event so we don't spam if focus toggles within 4 seconds
      const elapsed = Date.now() - lastExecutionTimeRef.current;
      if (elapsed > 4000) {
        executeRefresh();
      }
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        const elapsed = Date.now() - lastExecutionTimeRef.current;
        if (elapsed > 4000) {
          executeRefresh();
        }
      }
    };

    window.addEventListener('focus', handleFocus);
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      window.removeEventListener('focus', handleFocus);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [refreshOnFocus, executeRefresh]);

  // 2. Background polling interval (30-60s)
  useEffect(() => {
    if (!intervalMs || intervalMs <= 0) return;

    const timer = setInterval(() => {
      executeRefresh();
    }, intervalMs);

    return () => clearInterval(timer);
  }, [intervalMs, executeRefresh]);

  // 3. Imperative refresh callback for immediate post-action refresh
  const triggerRefresh = useCallback(() => {
    lastExecutionTimeRef.current = Date.now();
    try {
      void onRefreshRef.current();
    } catch (err) {
      console.error('[useAutoRefresh] Error during triggerRefresh:', err);
    }
  }, []);

  return { triggerRefresh };
}
