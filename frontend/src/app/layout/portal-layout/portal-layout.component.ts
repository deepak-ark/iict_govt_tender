import {
  AfterViewInit, Component, ElementRef, HostBinding, HostListener, OnInit, QueryList, ViewChild, ViewChildren, computed, effect, signal,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { AuthService } from '../../core/services/auth.service';
import { MenuService } from '../../core/services/menu.service';

/** Menus that are the student's own screens. */
const STUDENT_MENUS = new Set(['student_form', 'opportunities', 'application_history', 'cv_records', 'generate_resume']);

interface NavItem {
  label: string;
  path: string;
}

@Component({
  selector: 'app-portal-layout',
  standalone: true,
  imports: [CommonModule, RouterLink, RouterOutlet],
  templateUrl: './portal-layout.component.html',
  styleUrl: './portal-layout.component.scss',
})
export class PortalLayoutComponent implements OnInit, AfterViewInit {
  @HostBinding('class.grid-page-scroll-lock') get gridPageScrollLock(): boolean {
    const path = this.router.url.split('?')[0];
    return path === '/approved' || path === '/faculty/review';
  }

  @ViewChild('headerEl') headerEl?: ElementRef<HTMLElement>;
  @ViewChildren('measure') measureLinks!: QueryList<ElementRef<HTMLElement>>;
  /** How many links actually fit beside the logo and account block (measured), or null before the first measurement. */
  private fitCount = signal<number | null>(null);

  moreOpen = signal(false);
  menuOpen = signal(false);
  private viewportWidth = signal(window.innerWidth);

  /** Every menu the signed-in user has been granted on the Menu Access screen — the nav is
   * built from this list, so granting a menu to a role makes it appear without any code change.
   * (Menu Access itself is a Super Admin screen, not a grantable menu.) */
  readonly items = computed<NavItem[]>(() => {
    const menus = this.menu.menus();
    // Someone who has staff menus too (e.g. Super Admin sees every menu) gets the student-only
    // screens last, so the bar leads with the management screens.
    const mixed = menus.some((m) => !STUDENT_MENUS.has(m.code));
    const ordered = mixed ? [...menus.filter((m) => !STUDENT_MENUS.has(m.code)), ...menus.filter((m) => STUDENT_MENUS.has(m.code))] : menus;
    const list = ordered.map((m) => ({ label: m.label, path: m.route_path }));
    if (this.auth.hasRole('super_admin')) {
      list.splice(ordered.findIndex((m) => STUDENT_MENUS.has(m.code)) === -1 ? list.length : ordered.findIndex((m) => STUDENT_MENUS.has(m.code)), 0,
        { label: 'Menu Access', path: '/admin/menu-access' });
    }
    return list;
  });

  /** A rough guess used only until the real measurement below runs. */
  private readonly inlineLimit = computed(() => {
    const w = this.viewportWidth();
    return w >= 1700 ? 8 : w >= 1500 ? 6 : w >= 1300 ? 5 : w >= 1100 ? 3 : 2;
  });
  readonly visible = computed(() => {
    const all = this.items();
    const limit = this.fitCount() ?? this.inlineLimit();
    return all.length > limit ? all.slice(0, limit) : all;
  });
  readonly hidden = computed(() => this.items().slice(this.visible().length));

  constructor(public auth: AuthService, public menu: MenuService, private router: Router) {
    this.router.events.pipe(filter((e) => e instanceof NavigationEnd)).subscribe(() => {
      this.moreOpen.set(false);
      this.menuOpen.set(false);
      this.menu.refreshIfStale(30_000).subscribe();
    });
    // Whenever the set of menus changes, re-measure once the hidden measuring row has rendered.
    effect(() => { this.items(); setTimeout(() => this.fit(), 0); });
  }

  ngAfterViewInit(): void {
    setTimeout(() => this.fit(), 0);
  }

  /** Fits as many links as the header has room for next to the logo and the account block; the rest go under More. */
  private fit(): void {
    const header = this.headerEl?.nativeElement;
    const widths = this.measureLinks?.map((l) => l.nativeElement.offsetWidth) ?? [];
    if (!header || !widths.length) return;
    if (this.viewportWidth() <= 767) {
      this.fitCount.set(widths.length);
      return;
    }
    const style = getComputedStyle(header);
    const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const gap = parseFloat(style.columnGap) || 18;
    const brand = header.querySelector<HTMLElement>('.portal-brand')?.offsetWidth ?? 0;
    const account = header.querySelector<HTMLElement>('.portal-account')?.offsetWidth ?? 0;
    // On narrow windows the site's responsive CSS drops the menu onto its own row, where it can use the full width.
    const nav = header.querySelector<HTMLElement>('.portal-nav');
    const stacked = !!nav && nav.getBoundingClientRect().top - header.getBoundingClientRect().top > 40;
    const available = stacked
      ? header.clientWidth - padding - 8
      : header.clientWidth - padding - brand - account - gap * 2 - 8;

    const LINK_GAP = 8, MORE_BUTTON = 84;
    const total = (n: number) => widths.slice(0, n).reduce((sum, w) => sum + w + LINK_GAP, 0);
    if (total(widths.length) <= available) { this.fitCount.set(widths.length); return; }
    let n = widths.length - 1;
    while (n > 0 && total(n) + MORE_BUTTON > available) n--;
    this.fitCount.set(n);
  }

  ngOnInit(): void {
    this.menu.ensureLoaded().subscribe();
  }

  /** Coming back to the tab: pick up any Menu Access change made while it was in the background. */
  @HostListener('window:focus')
  onFocus(): void {
    this.menu.refreshIfStale(5_000).subscribe();
  }

  @HostListener('window:resize')
  onResize(): void {
    this.viewportWidth.set(window.innerWidth);
    setTimeout(() => this.fit(), 0);
  }

  @HostListener('document:click')
  closeMore(): void {
    this.moreOpen.set(false);
    this.menuOpen.set(false);
  }

  toggleMore(event: Event): void {
    event.stopPropagation();
    this.moreOpen.update((open) => !open);
  }

  toggleMenu(event: Event): void {
    event.stopPropagation();
    this.moreOpen.set(false);
    this.menuOpen.update((open) => !open);
  }

  closeMenu(): void {
    if (this.viewportWidth() <= 767) this.menuOpen.set(false);
  }

  /** A link is active for its own page and anything under it (the student form spans /wizard/*). */
  isActive(path: string): boolean {
    const base = path.startsWith('/wizard') ? '/wizard' : path;
    const url = this.router.url.split('?')[0];
    return url === base || url.startsWith(base + '/');
  }

  get hiddenActive(): boolean {
    return this.hidden().some((i) => this.isActive(i.path));
  }

  logout(): void {
    this.auth.logout();
  }
}
