import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AcademicService } from '../../../core/services/academic.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { Batch, BatchStatus, Program } from '../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';
import { BatchFormModalComponent } from '../modals/batch-form-modal.component';
import { BatchStudentsModalComponent } from '../modals/batch-students-modal.component';
import { AddStudentModalComponent } from '../modals/add-student-modal.component';
import { BulkField, BulkUploadModalComponent } from '../../../shared/bulk-upload/bulk-upload-modal.component';

/** Batches as a grid, with a Student Count that opens the batch's full student list
 * (Program › Batch › Students). Opened from a programme row, it shows just that programme's batches. */
@Component({
  selector: 'app-batch-management',
  standalone: true,
  imports: [
    CommonModule, FormsModule, RouterLink, DataGridComponent, GridCellDirective,
    BatchFormModalComponent, BatchStudentsModalComponent, AddStudentModalComponent, BulkUploadModalComponent,
  ],
  templateUrl: './batch-management.component.html',
  styleUrl: './batch-management.component.scss',
})
export class BatchManagementComponent implements OnInit {
  programs: Program[] = [];
  batches: Batch[] = [];
  loading = signal(true);
  filterProgramId: number | null = null;

  /** Add / edit popup, and the "students in this batch" popup. */
  formOpen = false;
  editingBatch: Batch | null = null;
  studentsFor: Batch | null = null;
  addStudentFor: Batch | null = null;
  bulkOpen = false;

  readonly bulkFields: BulkField[] = [
    { header: 'Program Code', key: 'program_code', required: true, aliases: ['Program'], sample: 'UG-GAME' },
    { header: 'Batch Name', key: 'name', required: true, sample: 'Game Dev Batch 4 (2027)' },
    { header: 'Batch Code', key: 'code', required: true, sample: 'IICT-GAME-2027-04' },
    { header: 'Year', key: 'year', required: true, sample: '2027' },
    { header: 'Capacity', key: 'capacity', sample: '30' },
    { header: 'Start Date', key: 'start_date', sample: '2027-01-10' },
    { header: 'End Date', key: 'end_date', sample: '2028-12-20' },
  ];
  readonly sendBulk = (rows: Record<string, string>[]) => this.academicService.bulkUploadBatches(rows);

  readonly columns: GridColumn[] = [
    { key: 'program_name', label: 'Program', filterable: true },
    { key: 'name', label: 'Batch Name', filterable: true },
    { key: 'code', label: 'Batch Code', filterable: true },
    { key: 'year', label: 'Year', filterable: true },
    { key: 'capacity', label: 'Capacity', align: 'center' },
    { key: 'student_count', label: 'Students', align: 'center', value: (b: Batch) => b.student_count ?? 0 },
    { key: 'status', label: 'Status', filterable: true },
    { key: 'teacher', label: 'Assigned Teacher', filterable: true, value: (b: Batch) => b.current_teacher?.full_name ?? 'Unassigned' },
    { key: 'actions', label: 'Actions', sortable: false, width: '180px' },
  ];

  constructor(
    private academicService: AcademicService,
    private programsService: ProgramsService,
    private route: ActivatedRoute,
    private router: Router,
  ) {}

  ngOnInit(): void {
    const fromProgram = Number(this.route.snapshot.queryParamMap.get('program'));
    this.filterProgramId = fromProgram > 0 ? fromProgram : null;
    this.programsService.listPrograms().subscribe((programs) => (this.programs = programs));
    this.reload();
  }

  get selectedProgram(): Program | null {
    return this.programs.find((p) => p.id === this.filterProgramId) ?? null;
  }

  onProgramFilterChange(): void {
    this.router.navigate([], {
      relativeTo: this.route, replaceUrl: true,
      queryParams: this.filterProgramId ? { program: this.filterProgramId } : {},
    });
    this.reload();
  }

  reload(): void {
    this.loading.set(true);
    this.academicService.listBatches({ programId: this.filterProgramId ?? undefined }).subscribe((batches) => {
      this.batches = batches;
      this.loading.set(false);
    });
  }

  openAdd(): void {
    this.editingBatch = null;
    this.formOpen = true;
  }

  openEdit(batch: Batch): void {
    this.editingBatch = batch;
    this.formOpen = true;
  }

  onSaved(): void {
    this.formOpen = false;
    this.editingBatch = null;
    this.reload();
  }

  setStatus(batch: Batch, status: BatchStatus): void {
    this.academicService.setBatchStatus(batch.id, status).subscribe((updated) => {
      this.batches = this.batches.map((b) => (b.id === batch.id ? { ...updated, student_count: b.student_count } : b));
    });
  }
}
