import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, switchMap, throwError } from 'rxjs';
import { AuthService } from '../services/auth.service';

const AUTH_ENDPOINTS = ['/auth/login', '/auth/refresh', '/auth/register'];

/** Attaches the JWT to every API call, and — the part that was missing —
 * transparently refreshes an expired access token on a 401 and retries the
 * request once, instead of letting the mutation just silently fail (which
 * is exactly what "clicking + Add does nothing" looks like to a user).
 * Still only a convenience: the backend re-checks the token and the RBAC
 * permission on every request regardless of what the Angular UI shows. */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const isApiCall = req.url.includes('/api/') || req.url.startsWith('api/');
  const isAuthEndpoint = AUTH_ENDPOINTS.some((path) => req.url.includes(path));

  const token = auth.getAccessToken();
  console.log('token', token);
  console.log('isApiCall', isApiCall);
  console.log('req url', req.url);

  const authedReq = token && isApiCall ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;

  return next(authedReq).pipe(
    catchError((error: HttpErrorResponse) => {
      if (error.status !== 401 || !isApiCall || isAuthEndpoint) {
        return throwError(() => error);
      }
      return auth.refreshAccessToken().pipe(
        switchMap((tokens) => {
          const retried = req.clone({ setHeaders: { Authorization: `Bearer ${tokens.access_token}` } });
          return next(retried);
        }),
        catchError((refreshError) => {
          // Refresh token is also invalid/expired — nothing left to do but
          // send the user back to log in, with the original error surfaced.
          auth.logout();
          return throwError(() => refreshError);
        }),
      );
    }),
  );
};
