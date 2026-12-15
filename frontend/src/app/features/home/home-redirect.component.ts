import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { MenuService } from '../../core/services/menu.service';

/** Menus that are the student's own screens. Staff menus are shown first in the nav. */
const STUDENT_MENUS = new Set(['student_form', 'opportunities', 'application_history', 'cv_records', 'generate_resume']);

/** Landing route: sends each role straight to the screen that matters to
 * them. Each candidate below re-checks the Super Admin's DB-driven menu
 * assignment (not just the role) before picking that target — otherwise
 * revoking a menu would send them straight into a redirect loop against
 * menuGuard on that same route. Teachers land on the first menu in the nav. */
@Component({
  selector: 'app-home-redirect',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="muted" style="padding:2rem" *ngIf="!noAccess">Loading…</div>
    <div style="padding:2rem" *ngIf="noAccess">
      <p>Your account doesn't have any menus assigned yet. Ask an administrator to grant access.</p>
      <button type="button" class="btn" (click)="auth.logout()">Log out</button>
    </div>
  `,
})
export class HomeRedirectComponent implements OnInit {
  noAccess = false;

  constructor(public auth: AuthService, private router: Router, private menuService: MenuService) {}

  ngOnInit(): void {
    this.menuService.ensureLoaded().subscribe(() => this.redirect());
  }

  private redirect(): void {
    // Faculty land on whatever menu is first in the nav — the same order
    // the header uses — so a grant from Menu Access becomes the landing page.
    if (this.auth.hasRole('teacher') && !this.auth.hasRole('student', 'admin', 'tpa', 'super_admin')) {
      const first = this.navMenus()[0];
      if (first) {
        this.router.navigateByUrl(first.route_path);
        return;
      }
    }

    // Every route this could send someone to is now menu-gated, so the
    // preference list below only names a menu CODE — the actual path is
    // looked up from what the server says this user actually has, never
    // hardcoded, so a revoked menu can never produce a redirect loop.
    const preferredCodes: Array<{ allowed: boolean; code: string }> = [
      { allowed: this.auth.hasRole('student'), code: 'student_form' },
      { allowed: this.auth.hasRole('student'), code: 'generate_resume' },
      { allowed: this.auth.hasRole('tpa', 'admin'), code: 'placement_crm' },
      { allowed: this.auth.hasRole('super_admin'), code: 'programs' },
    ];
    for (const p of preferredCodes) {
      if (!p.allowed) continue;
      const menuItem = this.menuService.menus().find((m) => m.code === p.code);
      if (menuItem) {
        this.router.navigateByUrl(menuItem.route_path);
        return;
      }
    }

    // None of the hand-picked defaults apply (e.g. an admin/TPA whose only
    // remaining grant is something like "Batches") — land on whichever
    // menu they do have, sorted the same way the nav itself is.
    const firstMenu = this.menuService.menus()[0];
    if (firstMenu) {
      this.router.navigateByUrl(firstMenu.route_path);
      return;
    }
    if (this.auth.hasRole('super_admin')) {
      this.router.navigateByUrl('/admin/menu-access');
      return;
    }
    this.noAccess = true;
  }

  /** Same order as the header: staff menus first, then the student's own screens. */
  private navMenus() {
    const menus = this.menuService.menus();
    const mixed = menus.some((m) => !STUDENT_MENUS.has(m.code));
    return mixed
      ? [...menus.filter((m) => !STUDENT_MENUS.has(m.code)), ...menus.filter((m) => STUDENT_MENUS.has(m.code))]
      : menus;
  }
}
