import { Injectable, computed, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { Observable, finalize, shareReplay, switchMap, tap, throwError } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ForgotPasswordResponse, ResetPasswordResponse, TokenResponse, User, VerifyResetTokenResponse } from '../models/domain.models';
import { MenuService } from './menu.service';

const ACCESS_TOKEN_KEY = 'iict_access_token';
const REFRESH_TOKEN_KEY = 'iict_refresh_token';
const USER_KEY = 'iict_user';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly currentUserSignal = signal<User | null>(this.readStoredUser());

  readonly currentUser = this.currentUserSignal.asReadonly();
  readonly isAuthenticated = computed(() => !!this.currentUserSignal());
  readonly roles = computed(() => this.currentUserSignal()?.roles ?? []);
  readonly initials = computed(() => {
    const user = this.currentUserSignal();
    if (!user) return '';
    return user.full_name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase();
  });

  constructor(private http: HttpClient, private router: Router, private menuService: MenuService) {}

  /** Resolves only once the user (and therefore `roles()`) is actually
   * available — callers that navigate on `next` (e.g. HomeRedirectComponent
   * reading `hasRole()`) would otherwise race the follow-up /auth/me call. */
  login(email: string, password: string): Observable<User> {
    this.menuService.reset(); // never carry a previous session's cached menus into this one
    return this.http.post<TokenResponse>(`${environment.apiBaseUrl}/auth/login`, { email, password }).pipe(
      tap((tokens) => {
        localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
        localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
      }),
      switchMap(() => this.fetchMe()),
    );
  }

  private refreshInFlight$: Observable<TokenResponse> | null = null;

  /** Access tokens expire in 30 minutes (ACCESS_TOKEN_EXPIRE_MINUTES). Without
   * this, an expired token makes every mutation fail with a 401 that nothing
   * surfaced to the user — clicking "+ Add" would just silently do nothing.
   * Shared via shareReplay so N concurrent 401s trigger exactly one refresh
   * call, not N of them. */
  refreshAccessToken(): Observable<TokenResponse> {
    if (this.refreshInFlight$) return this.refreshInFlight$;

    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (!refreshToken) return throwError(() => new Error('No refresh token available'));

    this.refreshInFlight$ = this.http
      .post<TokenResponse>(`${environment.apiBaseUrl}/auth/refresh`, { refresh_token: refreshToken })
      .pipe(
        tap((tokens) => {
          localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
          localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
        }),
        finalize(() => { this.refreshInFlight$ = null; }),
        shareReplay(1),
      );
    return this.refreshInFlight$;
  }

  fetchMe(): Observable<User> {
    return this.http.get<User>(`${environment.apiBaseUrl}/auth/me`).pipe(
      tap((user) => {
        localStorage.setItem(USER_KEY, JSON.stringify(user));
        this.currentUserSignal.set(user);
      }),
    );
  }

  logout(): void {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    this.currentUserSignal.set(null);
    this.menuService.reset();
    this.router.navigateByUrl('/login');
  }

  getAccessToken(): string | null {
    return localStorage.getItem(ACCESS_TOKEN_KEY);
  }

  hasRole(...roleCodes: string[]): boolean {
    return this.roles().some((r) => roleCodes.includes(r));
  }

  forgotPassword(email: string): Observable<ForgotPasswordResponse> {
    return this.http.post<ForgotPasswordResponse>(`${environment.apiBaseUrl}/auth/forgot-password`, { email });
  }

  verifyResetToken(token: string): Observable<VerifyResetTokenResponse> {
    return this.http.get<VerifyResetTokenResponse>(`${environment.apiBaseUrl}/auth/verify-reset-token`, {
      params: { token },
    });
  }

  resetPassword(token: string, newPassword: string): Observable<ResetPasswordResponse> {
    return this.http.post<ResetPasswordResponse>(`${environment.apiBaseUrl}/auth/reset-password`, {
      token,
      new_password: newPassword,
    });
  }

  private readStoredUser(): User | null {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  }
}

