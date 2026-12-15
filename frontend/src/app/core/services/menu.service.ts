import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, map, of, shareReplay, tap } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface MenuItem {
  id: number;
  code: string;
  label: string;
  route_path: string;
  sort_order: number;
}

export interface RoleSummary {
  id: number;
  code: string;
  name: string;
}

export interface RoleMenuMatrix {
  roles: RoleSummary[];
  menus: MenuItem[];
  assignments: Record<string, string[]>;
}

/** Drives both the Angular nav (which menus render) and the route guards
 * (which routes are reachable) from the Super Admin's Menu Access screen —
 * see menus.py's /menus/me. Cached per session via ensureLoaded() so a
 * route guard evaluated on a hard refresh/direct URL nav waits for the real
 * answer instead of racing an empty signal. */
@Injectable({ providedIn: 'root' })
export class MenuService {
  private readonly base = `${environment.apiBaseUrl}/menus`;
  private readonly menusSignal = signal<MenuItem[]>([]);
  readonly menus = this.menusSignal.asReadonly();

  private loaded$: Observable<MenuItem[]> | null = null;
  private loadedAt = 0;

  constructor(private http: HttpClient) {}

  ensureLoaded(): Observable<MenuItem[]> {
    if (!this.loaded$) {
      this.loaded$ = this.http.get<MenuItem[]>(`${this.base}/me`).pipe(
        tap((m) => { this.menusSignal.set(m); this.loadedAt = Date.now(); }),
        shareReplay(1),
      );
    }
    return this.loaded$;
  }

  /** Fetches the user's menus again so a change the Super Admin just made on Menu Access shows up without
   * the user having to log out and back in. Skipped when the list was loaded within `maxAgeMs`. */
  refreshIfStale(maxAgeMs = 10_000): Observable<MenuItem[]> {
    if (this.loaded$ && Date.now() - this.loadedAt < maxAgeMs) return of(this.menusSignal());
    this.loaded$ = null;
    return this.ensureLoaded().pipe(map((m) => m));
  }

  has(code: string): boolean {
    return this.menusSignal().some((m) => m.code === code);
  }

  /** Called on login/logout so a different user's session in the same tab
   * never sees the previous user's cached menu list. */
  reset(): void {
    this.loaded$ = null;
    this.loadedAt = 0;
    this.menusSignal.set([]);
  }

  getMatrix() {
    return this.http.get<RoleMenuMatrix>(`${this.base}/matrix`);
  }

  setRoleMenus(roleId: number, menuCodes: string[]) {
    return this.http.put<string[]>(`${this.base}/roles/${roleId}`, { menu_codes: menuCodes });
  }
}
