import { type ComponentType, lazy } from 'react';

/**
 * Lazy loads a component with single reload fallback on chunk load failure
 * (e.g. after a new production deployment when older chunks are no longer available).
 */
export function lazyWithRetry<T extends ComponentType<any>>(
  factory: () => Promise<any>,
  namedExport?: string,
) {
  return lazy(async () => {
    const pageHasAlreadyBeenReloaded = sessionStorage.getItem('chunk_reload_retry');
    try {
      const module = await factory();
      sessionStorage.removeItem('chunk_reload_retry');

      if (namedExport && module && module[namedExport]) {
        return { default: module[namedExport] };
      }
      if (module && 'default' in module && module.default) {
        return module;
      }
      const firstFn = Object.values(module || {}).find((val) => typeof val === 'function');
      if (firstFn) {
        return { default: firstFn as T };
      }
      return module;
    } catch (error) {
      if (!pageHasAlreadyBeenReloaded) {
        sessionStorage.setItem('chunk_reload_retry', 'true');
        window.location.reload();
        return new Promise<{ default: T }>(() => {});
      }
      sessionStorage.removeItem('chunk_reload_retry');
      throw error;
    }
  });
}
