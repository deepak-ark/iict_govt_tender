import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { map } from 'rxjs';
import { AuthService } from '../services/auth.service';
import { MenuService } from '../services/menu.service';

/** Same shape as roleGuard, but checks the Super Admin's DB-driven menu
 * assignment (see menus.py) instead of a hardcoded role list — waits for
 * ensureLoaded() so a hard refresh / direct URL nav doesn't race an empty
 * menu list. Client-side only for UX; the real gate is still the backend's
 * require_permission/require_role on the underlying endpoints. */
export function menuGuard(menuCode: string): CanActivateFn {
  return () => {
    const auth = inject(AuthService);
    const menuService = inject(MenuService);
    const router = inject(Router);
    if (!auth.isAuthenticated()) return router.parseUrl('/login');

    // Re-check with the server when the cached list is a few seconds old, so newly granted (or removed)
    // menus take effect on the next click rather than at the next login.
    return menuService.refreshIfStale().pipe(
      map(() => (menuService.has(menuCode) ? true : router.parseUrl('/'))),
    );
  };
}
