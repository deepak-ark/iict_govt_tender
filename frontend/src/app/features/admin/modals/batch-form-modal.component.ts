import { Component, EventEmitter, Input, OnInit, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import Swal from 'sweetalert2';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, BatchCreatePayload, Program, Teacher } from '../../../core/models/domain.models';
import { istYear } from '../../../core/utils/ist';

/** Add / Edit Batch popup. Used from the Programs grid (programme pre-selected and
 * locked, so the batch is created directly against that programme) and the Batches grid. */
@Component({
  selector: 'app-batch-form-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="app-modal" (click)="close()" role="dialog" aria-modal="true" aria-labelledby="batchFormTitle">
      <div class="app-modal-panel" (click)="$event.stopPropagation()">
        <header class="app-modal-head">
          <div>
            <h2 id="batchFormTitle">{{ batch ? 'Edit Batch' : 'Add Batch' }}</h2>
            <!-- <p *ngIf="programName">Program: <strong>{{ programName }}</strong></p> -->
          </div>
          <button type="button" class="app-modal-close" (click)="close()" aria-label="Close">&times;</button>
        </header>

        <div class="app-modal-body">
          <div class="modal-grid">
            <label class="field span-2" *ngIf="!lockedProgram">
              <span class="form-label">Program <span class="required">*</span></span>
              <select class="form-select" [(ngModel)]="draft.program_id" name="program" [disabled]="!!batch">
                <option *ngFor="let p of programs" [ngValue]="p.id">{{ p.name }}</option>
              </select>
            </label>
            <label class="field span-2">
              <span class="form-label">Batch Name <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.name" name="name" placeholder="e.g. Game Dev Batch 2 (2026)" />
            </label>
            <label class="field">
              <span class="form-label">Batch Code <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.code" name="code" placeholder="e.g. IICT-GAME-2026-02" />
            </label>
            <label class="field">
              <span class="form-label">Batch Year <span class="required">*</span></span>
              <input class="form-control" type="number" [(ngModel)]="draft.year" name="year" />
            </label>
            <label class="field">
              <span class="form-label">Capacity</span>
              <input class="form-control" type="number" min="1" [(ngModel)]="draft.capacity" name="capacity" />
            </label>
            <label class="field span-2" *ngIf="teachers.length">
              <span class="form-label">Teacher <span class="text-muted">(optional)</span></span>
              <select class="form-select" [(ngModel)]="teacherId" name="teacher">
                <option [ngValue]="null">— No teacher yet —</option>
                <option *ngFor="let t of teachers" [ngValue]="t.id">
                  {{ t.full_name }}{{ t.faculty_type ? ' (' + t.faculty_type + ')' : '' }}
                </option>
              </select>
            </label>
          </div>
          <p class="error-text mt-2 mb-0" *ngIf="error()">{{ error() }}</p>
        </div>

        <footer class="app-modal-foot">
          <button type="button" class="btn" (click)="close()" [disabled]="saving()">Cancel</button>
          <button type="button" class=" btn-common" (click)="save()" [disabled]="saving() || !canSave">
            {{ saving() ? 'Saving…' : (batch ? 'Save changes' : 'Create batch') }}
          </button>
        </footer>
      </div>
    </div>
  `,
})
export class BatchFormModalComponent implements OnInit {
  @Input() programs: Program[] = [];
  /** Pre-selects (and locks) the programme — "Add Batch" straight from a programme row. */
  @Input() programId: number | null = null;
  /** Set to edit an existing batch. */
  @Input() batch: Batch | null = null;
  @Output() saved = new EventEmitter<Batch>();
  @Output() closed = new EventEmitter<void>();

  draft: BatchCreatePayload = { program_id: 0, name: '', code: '', year: istYear(), start_date: null, end_date: null, capacity: null };
  teachers: Teacher[] = [];
  teacherId: number | null = null;
  saving = signal(false);
  error = signal<string | null>(null);

  constructor(private academicService: AcademicService) {}

  ngOnInit(): void {
    if (this.batch) {
      const b = this.batch;
      this.teacherId = b.current_teacher?.id ?? null;
      this.draft = { program_id: b.program_id, name: b.name, code: b.code, year: b.year, start_date: b.start_date, end_date: b.end_date, capacity: b.capacity };
    } else {
      this.draft.program_id = this.programId ?? this.programs[0]?.id ?? 0;
    }
    // The field is simply hidden if the teacher list is unavailable.
    this.academicService.listTeachers().subscribe({ next: (t) => (this.teachers = t), error: () => (this.teachers = []) });
  }

  get lockedProgram(): boolean {
    return !this.batch && this.programId !== null;
  }

  get programName(): string {
    return this.programs.find((p) => p.id === this.draft.program_id)?.name ?? this.batch?.program_name ?? '';
  }

  get canSave(): boolean {
    return !!(this.draft.name?.trim() && this.draft.code?.trim() && this.draft.program_id && this.draft.year);
  }

  close(): void {
    if (!this.saving()) this.closed.emit();
  }

  save(): void {
    this.saving.set(true);
    this.error.set(null);
    const done = {
      next: (b: Batch) => { this.saving.set(false); this.saved.emit(b); },
      error: (err: any) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not save the batch — check the batch code is unique for this program.');
      },
    };
    if (this.batch) {
      const { program_id, ...updatable } = this.draft;
      const batchId = this.batch.id;
      const before = this.batch.current_teacher?.id ?? null;
      this.academicService.updateBatch(batchId, updatable).subscribe({
        next: (updated) => {
          if (this.teacherId === before) return done.next(updated);
          const change = this.teacherId === null
            ? this.academicService.unassignBatch(batchId)
            : before === null
              ? this.academicService.assignBatch(this.teacherId, batchId)
              : this.academicService.reassignBatch(batchId, this.teacherId);
          change.subscribe({
            next: (b) => done.next(b),
            error: () => {
              Swal.fire({ icon: 'warning', title: 'Batch saved', text: 'The teacher could not be changed. Use Teacher Assignment to change it.' });
              done.next(updated);
            },
          });
        },
        error: done.error,
      });
    } else {
      this.academicService.createBatch(this.draft).subscribe({
        next: (created) => {
          if (!this.teacherId) return done.next(created);
          this.academicService.assignBatch(this.teacherId, created.id).subscribe({
            next: (assigned) => done.next(assigned),
            // The batch exists; only the teacher assignment failed — keep the batch and say so.
            error: () => {
              Swal.fire({ icon: 'warning', title: 'Batch created', text: 'The teacher could not be assigned. Assign them from Teacher Assignment.' });
              done.next(created);
            },
          });
        },
        error: done.error,
      });
    }
  }
}
