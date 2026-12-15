import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, BatchStudent } from '../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';
import { AddStudentModalComponent } from './add-student-modal.component';
import { UsersService } from '../../../core/services/users.service';
import { BulkField, BulkUploadModalComponent } from '../../../shared/bulk-upload/bulk-upload-modal.component';

/** Everyone enrolled in a batch (Program → Batch → Students), opened from the Student Count. */
@Component({
  selector: 'app-batch-students-modal',
  standalone: true,
  imports: [CommonModule, DataGridComponent, GridCellDirective, AddStudentModalComponent, BulkUploadModalComponent],
  template: `
    <div class="app-modal" (click)="close()" role="dialog" aria-modal="true" aria-labelledby="batchStudentsTitle">
      <div class="app-modal-panel wide" (click)="$event.stopPropagation()">
        <header class="app-modal-head">
          <div>
            <h2 id="batchStudentsTitle">Students in {{ batch.name }}</h2>
            <p>{{ batch.program_name }} &rsaquo; {{ batch.name }} &rsaquo; <strong>{{ students.length }}</strong> student{{ students.length === 1 ? '' : 's' }}</p>
          </div>
          <div class="head-actions">
            <button type="button" class="btn" (click)="bulkOpen = true"><i class="bi bi-upload"></i> Bulk Upload</button>
            <button type="button" class="btn btn-primary primary" (click)="addStudentOpen = true">+ Add Student</button>
            <button type="button" class="app-modal-close" (click)="close()" aria-label="Close">&times;</button>
          </div>
        </header>

        <div class="app-modal-body">
          <p class="error-text" *ngIf="error">{{ error }}</p>
          <app-data-grid
            [columns]="columns" [rows]="students" [loading]="loading" [pageSize]="10" [exportName]="'students-' + batch.code" [pageSizeOptions]="[10, 25, 50]"
            emptyText="No students are enrolled in this batch yet — use Add Student."
          >
            <ng-template gridCell="approval_status" let-s>
              <span class="pill" [class.pill-ok]="s.approval_status === 'approved'" [class.pill-wait]="s.approval_status !== 'approved'">
                {{ statusLabel(s.approval_status) }}
              </span>
            </ng-template>
          </app-data-grid>
        </div>

        <!-- <footer class="app-modal-foot">
          <button type="button" class="btn" (click)="close()">Close</button>
        </footer> -->
      </div>
    </div>

    <app-bulk-upload-modal
      *ngIf="bulkOpen" [title]="'Bulk upload students to ' + batch.name" noun="student" [fields]="bulkFields" [send]="sendBulk"
      [emailOption]="true" [credentials]="true" [note]="'Every student in the file is enrolled in ' + batch.name + '.'"
      (done)="onStudentAdded()" (closed)="bulkOpen = false"
    ></app-bulk-upload-modal>

    <app-add-student-modal *ngIf="addStudentOpen" [batch]="batch" (created)="onStudentAdded()" (closed)="addStudentOpen = false"></app-add-student-modal>
  `,
  styles: [`
    .head-actions { display: flex; align-items: center; gap: 12px; }
    .pill { display: inline-block; padding: 0 6px; border-radius: 3px; font-size: 11px; line-height: 16px;
            font-weight: 700; letter-spacing: .02em; text-transform: uppercase; }
    .pill-ok { background: #d7f2df; color: #1e7a3c; }
    .pill-wait { background: #fef3c7; color: #92400e; }
  `],
})
export class BatchStudentsModalComponent implements OnInit {
  @Input({ required: true }) batch!: Batch;
  @Output() closed = new EventEmitter<void>();
  /** Fires when students were added, so the grid behind can refresh its counts. */
  @Output() changed = new EventEmitter<void>();

  addStudentOpen = false;
  bulkOpen = false;

  readonly bulkFields: BulkField[] = [
    { header: 'Student ID', key: 'student_code', required: true, aliases: ['Student Code', 'Enrollment No'], sample: 'IICT2026-0042' },
    { header: 'First Name', key: 'first_name', required: true, sample: 'Asha' },
    { header: 'Last Name', key: 'last_name', required: true, sample: 'Verma' },
    { header: 'Email', key: 'email', required: true, sample: 'asha.verma@example.com' },
    { header: 'Phone', key: 'phone', required: true, sample: '9876543210' },
  ];
  readonly sendBulk = (rows: Record<string, string>[], options: { sendEmails: boolean }) =>
    this.usersService.bulkUploadStudents(rows, { batchId: this.batch.id, sendEmails: options.sendEmails });
  students: BatchStudent[] = [];
  loading = true;
  error: string | null = null;

  readonly columns: GridColumn[] = [
    { key: 'student_code', label: 'Student ID', filterable: true },
    { key: 'full_name', label: 'Name', filterable: true },
    { key: 'email', label: 'Email', filterable: true },
    { key: 'phone', label: 'Phone' },
    { key: 'city', label: 'City', filterable: true },
    { key: 'approval_status', label: 'Status', filterable: false },
  ];

  constructor(private academicService: AcademicService, private usersService: UsersService) { }

  ngOnInit(): void {
    this.load();
  }

  private load(): void {
    this.academicService.listBatchStudents(this.batch.id).subscribe({
      next: (rows) => { this.students = rows; this.loading = false; },
      error: (err) => { this.loading = false; this.error = err?.error?.detail?.message ?? 'Could not load the students.'; },
    });
  }

  onStudentAdded(): void {
    this.load();
    this.changed.emit();
  }

  statusLabel(status: string): string {
    return status.replace(/_/g, ' ');
  }

  close(): void {
    this.closed.emit();
  }
}
