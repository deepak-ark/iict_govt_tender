import { Component, OnInit, signal } from '@angular/core';
import { CommonModule, DatePipe } from '@angular/common';
import Swal from 'sweetalert2';
import { AcademicService } from '../../../core/services/academic.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { AssignmentLogEntry, Batch, Program, Teacher } from '../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';
import { AssignTeacherModalComponent } from '../modals/assign-teacher-modal.component';
import { ReassignBatchModalComponent } from '../modals/reassign-batch-modal.component';
import { BulkField, BulkUploadModalComponent } from '../../../shared/bulk-upload/bulk-upload-modal.component';

interface AssignmentRow {
  teacherId: number;
  teacherName: string;
  facultyType: string;
  programId: number;
  programName: string;
  batchId: number;
  batchName: string;
  status: string;
  assignedAt: string | null;
}

/** Who teaches which batch, as a grid. Assigning happens in a popup; each row can be
 * reassigned (popup) or unassigned. */
@Component({
  selector: 'app-teacher-assignment',
  standalone: true,
  imports: [CommonModule, DataGridComponent, GridCellDirective, AssignTeacherModalComponent, ReassignBatchModalComponent, BulkUploadModalComponent],
  providers: [DatePipe],
  templateUrl: './teacher-assignment.component.html',
  styleUrl: './teacher-assignment.component.scss',
})
export class TeacherAssignmentComponent implements OnInit {
  teachers: Teacher[] = [];
  programs: Program[] = [];
  log: AssignmentLogEntry[] = [];
  rows: AssignmentRow[] = [];
  loading = signal(true);
  error = signal<string | null>(null);

  assignOpen = false;
  bulkOpen = false;

  readonly bulkFields: BulkField[] = [
    { header: 'Teacher Email', key: 'teacher_email', required: true, aliases: ['Email', 'Faculty Email'], sample: 'faculty@iict.example' },
    { header: 'Program Code', key: 'program_code', required: true, aliases: ['Program'], sample: 'UG-GAME' },
    { header: 'Batch Code', key: 'batch_code', required: true, aliases: ['Batch'], sample: 'IICT-GAME-2027-04' },
  ];
  readonly sendBulk = (rows: Record<string, string>[]) => this.academicService.bulkAssignTeachers(rows);
  /** Pre-selected teacher for the Assign popup (from a row's "Assign more"). */
  assignTeacherId: number | null = null;
  reassigning: AssignmentRow | null = null;

  readonly columns: GridColumn[] = [
    { key: 'teacherName', label: 'Teacher', filterable: true },
    { key: 'facultyType', label: 'Faculty Type', filterable: true },
    { key: 'programName', label: 'Program', filterable: true },
    { key: 'batchName', label: 'Batch', filterable: true },
    { key: 'assignedAt', label: 'Assignment Date', value: (r: AssignmentRow) => this.date.transform(r.assignedAt, 'mediumDate') ?? '' },
    { key: 'status', label: 'Status', filterable: true },
    { key: 'actions', label: 'Actions', sortable: false, width: '260px' },
  ];

  constructor(
    private academicService: AcademicService,
    private programsService: ProgramsService,
    private date: DatePipe,
  ) {}

  ngOnInit(): void {
    this.programsService.listPrograms().subscribe((p) => (this.programs = p));
    this.reload();
  }

  reload(): void {
    this.loading.set(true);
    this.academicService.listTeachers().subscribe((teachers) => {
      this.teachers = teachers;
      this.academicService.listAssignmentLog().subscribe((log) => {
        this.log = log;
        this.buildRows();
        this.loading.set(false);
      });
    });
  }

  private buildRows(): void {
    this.rows = this.teachers.flatMap((teacher) =>
      teacher.assigned_batches.map((batch) => {
        const latest = this.log
          .filter((l) => l.batch_id === batch.id && l.teacher_id === teacher.id)
          .sort((a, b) => b.id - a.id)[0];
        return {
          teacherId: teacher.id, teacherName: teacher.full_name,
          facultyType: teacher.faculty_type === 'guest' ? 'Guest' : 'Permanent',
          programId: batch.program_id, programName: batch.program_name,
          batchId: batch.id, batchName: batch.name, status: batch.status,
          assignedAt: latest?.created_at ?? null,
        };
      }),
    );
  }

  openAssign(teacherId: number | null = null): void {
    this.assignTeacherId = teacherId;
    this.assignOpen = true;
  }

  async unassign(row: AssignmentRow): Promise<void> {
    const { isConfirmed } = await Swal.fire({
      icon: 'warning',
      title: 'Unassign this batch?',
      text: `${row.teacherName} will no longer be assigned to ${row.batchName}.`,
      showCancelButton: true,
      confirmButtonText: 'Unassign',
    });
    if (!isConfirmed) return;
    this.error.set(null);
    this.academicService.unassignBatch(row.batchId).subscribe({
      next: () => this.reload(),
      error: (err) => this.error.set(err?.error?.detail?.message ?? 'Could not unassign this batch.'),
    });
  }

  onReassigned(): void {
    this.reassigning = null;
    this.reload();
  }
}
