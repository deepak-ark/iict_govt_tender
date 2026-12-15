import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

/** Named to mirror the ICT_NEW project's is-student-auth / is-faculty-auth
 * guard convention. Client-side only for UX (hide the route); the real gate
 * is the backend's `require_permission`/`require_role` on every endpoint. */
export function roleGuard(...roleCodes: string[]): CanActivateFn {
  return () => {
    const auth = inject(AuthService);
    const router = inject(Router);
    if (!auth.isAuthenticated()) return router.parseUrl('/login');
    if (auth.hasRole(...roleCodes)) return true;
    return router.parseUrl('/');
  };
}
