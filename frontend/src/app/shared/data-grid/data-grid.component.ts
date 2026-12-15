import {
  Component, ContentChildren, Directive, HostListener, Input, OnChanges, QueryList, SimpleChanges, TemplateRef,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ExcelService } from '../../core/services/excel.service';
import { istToday } from '../../core/utils/ist';

export interface GridColumn {
  key: string;
  label: string;
  /** Shows a filter icon in the header that opens a "contains" text filter. */
  filterable?: boolean;
  /** Click the header label to sort. On by default; turn off for action columns. */
  sortable?: boolean;
  width?: string;
  align?: 'left' | 'center' | 'right';
  /** Leave this column out of the Excel export (the Actions column always is). */
  export?: boolean;
  /** What to filter / sort / show when the cell has no custom template. Defaults to row[key]. */
  value?: (row: any) => string | number | null | undefined;
}

/** Marks a custom cell: `<ng-template gridCell="status" let-row>…</ng-template>`. */
@Directive({ selector: 'ng-template[gridCell]', standalone: true })
export class GridCellDirective {
  @Input('gridCell') key = '';
  constructor(public template: TemplateRef<unknown>) {}
}

/** A client-side data grid: striped rows, per-column filters, sortable headers and
 * page-size / first-prev-next-last pagination. */
@Component({
  selector: 'app-data-grid',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './data-grid.component.html',
  styleUrl: './data-grid.component.scss',
})
export class DataGridComponent implements OnChanges {
  @Input() columns: GridColumn[] = [];
  @Input() rows: any[] = [];
  @Input() loading = false;
  @Input() emptyText = 'No records found.';
  @Input() pageSizeOptions: number[] = [10, 20, 50, 100];
  @Input() pageSize = 10;
  /** File name (without .xlsx) for "Export to Excel"; the export has every filtered row, not just this page. */
  @Input() exportName = 'export';
  @Input() exportable = true;
  exporting = false;
  @ContentChildren(GridCellDirective) cells!: QueryList<GridCellDirective>;

  filters: Record<string, string> = {};
  openFilter: string | null = null;
  sortKey: string | null = null;
  sortDir: 'asc' | 'desc' = 'asc';
  page = 1;

  view: any[] = []; // filtered + sorted
  pageRows: any[] = [];

  constructor(private excel: ExcelService) {}

  /** Exports what you're looking at: every row matching the column filters, in the current sort order. */
  async exportExcel(): Promise<void> {
    const cols = this.columns.filter((c) => c.export !== false && c.key !== 'actions');
    this.exporting = true;
    try {
      const rows = this.view.map((row) =>
        cols.map((c) => {
          const v = this.cellValue(row, c);
          return typeof v === 'number' ? v : (v ?? '');
        }),
      );
      const stamp = istToday();
      await this.excel.download(`${this.exportName}-${stamp}`, cols.map((c) => c.label), rows);
    } finally {
      this.exporting = false;
    }
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['rows'] || changes['columns']) this.recompute();
  }

  @HostListener('document:click')
  closeFilter(): void {
    this.openFilter = null;
  }

  // ---- data ----

  cellValue(row: any, col: GridColumn): string | number | null | undefined {
    return col.value ? col.value(row) : row?.[col.key];
  }

  display(row: any, col: GridColumn): string {
    const v = this.cellValue(row, col);
    return v === null || v === undefined || v === '' ? '—' : String(v);
  }

  template(key: string): TemplateRef<unknown> | null {
    return this.cells?.find((c) => c.key === key)?.template ?? null;
  }

  recompute(): void {
    let out = this.rows ?? [];
    for (const col of this.columns) {
      const needle = (this.filters[col.key] ?? '').trim().toLowerCase();
      if (needle) out = out.filter((r) => String(this.cellValue(r, col) ?? '').toLowerCase().includes(needle));
    }
    const sortCol = this.columns.find((c) => c.key === this.sortKey);
    if (sortCol) {
      const dir = this.sortDir === 'asc' ? 1 : -1;
      out = [...out].sort((a, b) => {
        const x = this.cellValue(a, sortCol), y = this.cellValue(b, sortCol);
        if (typeof x === 'number' && typeof y === 'number') return (x - y) * dir;
        return String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true, sensitivity: 'base' }) * dir;
      });
    }
    this.view = out;
    this.page = Math.min(this.page, this.totalPages);
    this.slice();
  }

  private slice(): void {
    const start = (this.page - 1) * this.pageSize;
    this.pageRows = this.view.slice(start, start + this.pageSize);
  }

  // ---- header ----

  sort(col: GridColumn): void {
    if (col.sortable === false) return;
    if (this.sortKey === col.key) this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
    else { this.sortKey = col.key; this.sortDir = 'asc'; }
    this.recompute();
  }

  toggleFilter(col: GridColumn, event: Event): void {
    event.stopPropagation();
    this.openFilter = this.openFilter === col.key ? null : col.key;
  }

  onFilterChange(): void {
    this.page = 1;
    this.recompute();
  }

  clearFilter(col: GridColumn): void {
    this.filters[col.key] = '';
    this.onFilterChange();
  }

  // ---- pagination ----

  get total(): number { return this.view.length; }
  get totalPages(): number { return Math.max(1, Math.ceil(this.total / this.pageSize)); }
  get rangeStart(): number { return this.total ? (this.page - 1) * this.pageSize + 1 : 0; }
  get rangeEnd(): number { return Math.min(this.page * this.pageSize, this.total); }

  goTo(page: number): void {
    this.page = Math.min(this.totalPages, Math.max(1, page));
    this.slice();
  }

  onPageSizeChange(): void {
    this.page = 1;
    this.recompute();
  }
}
