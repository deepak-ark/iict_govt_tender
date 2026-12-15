import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MenuService, RoleMenuMatrix, RoleSummary } from '../../../core/services/menu.service';

@Component({
  selector: 'app-menu-access',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './menu-access.component.html',
})
export class MenuAccessComponent implements OnInit {
  matrix: RoleMenuMatrix | null = null;

  // role code -> working set of checked menu codes, edited locally until Save
  private pending: Record<string, Set<string>> = {};

  saving = signal<string | null>(null);
  savedRole = signal<string | null>(null);
  error = signal<string | null>(null);

  constructor(private menuService: MenuService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.menuService.getMatrix().subscribe((m) => {
      this.matrix = m;
      this.pending = {};
      for (const role of m.roles) {
        this.pending[role.code] = new Set(m.assignments[role.code] ?? []);
      }
    });
  }

  isChecked(roleCode: string, menuCode: string): boolean {
    return this.pending[roleCode]?.has(menuCode) ?? false;
  }

  toggle(roleCode: string, menuCode: string): void {
    const set = this.pending[roleCode];
    if (!set) return;
    if (set.has(menuCode)) set.delete(menuCode);
    else set.add(menuCode);
  }

  save(role: RoleSummary): void {
    this.error.set(null);
    this.savedRole.set(null);
    this.saving.set(role.code);
    const menuCodes = Array.from(this.pending[role.code] ?? []);
    this.menuService.setRoleMenus(role.id, menuCodes).subscribe({
      next: () => {
        this.saving.set(null);
        this.savedRole.set(role.name);
      },
      error: (err) => {
        this.saving.set(null);
        this.error.set(err?.error?.detail?.message ?? `Could not save menu access for ${role.name}.`);
      },
    });
  }
}
