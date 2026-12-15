import { Component, OnInit, signal } from '@angular/core';
import { CommonModule, DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AdminRequestFilters, AdminRequestsService } from '../../../core/services/admin-requests.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { AcademicService } from '../../../core/services/academic.service';
import { AdminRequestRow, AdminRequestSummary, Batch, Program } from '../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';

/** Every student submission as a grid (column filters, sorting, paging, Excel export), with the
 * summary cards on top; the Program / Batch / Status dropdowns narrow what is loaded. */
@Component({
  selector: 'app-request-analytics',
  standalone: true,
  imports: [CommonModule, FormsModule, DataGridComponent, GridCellDirective],
  providers: [DatePipe],
  templateUrl: './request-analytics.component.html',
  styleUrl: './request-analytics.component.scss',
})
export class RequestAnalyticsComponent implements OnInit {
  summary: AdminRequestSummary | null = null;
  rows: AdminRequestRow[] = [];
  loading = signal(true);

  programs: Program[] = [];
  batches: Batch[] = [];

  filters: AdminRequestFilters = {};

  private day = (value: string | null) => this.date.transform(value, 'mediumDate') ?? '';

  readonly columns: GridColumn[] = [
    { key: 'student_name', label: 'Student', filterable: true },
    { key: 'program_name', label: 'Program', filterable: true },
    { key: 'batch_name', label: 'Batch', filterable: true },
    { key: 'request_type', label: 'Type', filterable: true },
    { key: 'submitted_at', label: 'Submitted', value: (r: AdminRequestRow) => this.day(r.submitted_at) },
    { key: 'assigned_faculty_name', label: 'Faculty', filterable: true },
    { key: 'status', label: 'Status', filterable: true, value: (r: AdminRequestRow) => this.statusLabel(r.status) },
    { key: 'reviewed_at', label: 'Reviewed', value: (r: AdminRequestRow) => this.day(r.reviewed_at) },
    {
      key: 'remarks',
      label: 'Remarks',
      filterable: true,
      value: (r: AdminRequestRow) => (r.status === 'approved' ? (r.remarks || 'Completed') : (r.remarks || '—')),
    },
    { key: 'updated_at', label: 'Last Updated', value: (r: AdminRequestRow) => this.day(r.updated_at) },
  ];

  constructor(
    private adminRequestsService: AdminRequestsService,
    private programsService: ProgramsService,
    private academicService: AcademicService,
    private date: DatePipe,
  ) {}

  ngOnInit(): void {
    this.programsService.listPrograms().subscribe((p) => (this.programs = p));
    this.academicService.listBatches().subscribe((b) => (this.batches = b));
    this.loadSummary();
    this.loadRows();
  }

  statusLabel(status: string): string {
    return status.replace(/_/g, ' ');
  }

  loadSummary(): void {
    this.adminRequestsService.summary().subscribe((s) => (this.summary = s));
  }

  loadRows(): void {
    this.loading.set(true);
    this.adminRequestsService.list(this.filters).subscribe((rows) => {
      this.rows = rows;
      this.loading.set(false);
    });
  }

  /** Batches offered in the dropdown follow the chosen program. */
  get batchOptions(): Batch[] {
    return this.filters.program_id ? this.batches.filter((b) => b.program_id === this.filters.program_id) : this.batches;
  }

  onProgramChange(): void {
    this.filters.batch_id = null;
    this.loadRows();
  }

  onFilterChange(): void {
    this.loadRows();
  }

  clearFilters(): void {
    this.filters = {};
    this.loadRows();
  }
}
