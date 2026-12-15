import { Component, EventEmitter, Input, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AcademicService } from '../../../core/services/academic.service';
import { Teacher } from '../../../core/models/domain.models';

/** Reassign popup: moves one batch from its current teacher to another (and logs it). */
@Component({
  selector: 'app-reassign-batch-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="app-modal" (click)="close()" role="dialog" aria-modal="true" aria-labelledby="reassignTitle">
      <div class="app-modal-panel" (click)="$event.stopPropagation()">
        <header class="app-modal-head">
          <div>
            <h2 id="reassignTitle">Reassign Batch</h2>
            <p>{{ programName }} &rsaquo; <strong>{{ batchName }}</strong></p>
          </div>
          <button type="button" class="app-modal-close" (click)="close()" aria-label="Close">&times;</button>
        </header>

        <div class="app-modal-body">
          <p class="mb-2">Currently assigned to <strong>{{ currentTeacherName }}</strong>.</p>
          <label class="field">
            <span class="form-label">Reassign to <span class="required">*</span></span>
            <select class="form-select" [(ngModel)]="newTeacherId" name="newTeacher">
              <option [ngValue]="null">&mdash; Select teacher &mdash;</option>
              <option *ngFor="let t of teachers" [ngValue]="t.id" [disabled]="t.id === currentTeacherId">{{ t.full_name }}</option>
            </select>
          </label>
          <p class="error-text mt-2 mb-0" *ngIf="error()">{{ error() }}</p>
        </div>

        <footer class="app-modal-foot">
          <button type="button" class="btn" (click)="close()" [disabled]="saving()">Cancel</button>
          <button type="button" class="btn-common" (click)="save()" [disabled]="!newTeacherId || saving()">
            {{ saving() ? 'Reassigning…' : 'Reassign' }}
          </button>
        </footer>
      </div>
    </div>
  `,
})
export class ReassignBatchModalComponent {
  @Input({ required: true }) batchId!: number;
  @Input() batchName = '';
  @Input() programName = '';
  @Input() currentTeacherId: number | null = null;
  @Input() currentTeacherName = '';
  @Input() teachers: Teacher[] = [];
  @Output() done = new EventEmitter<void>();
  @Output() closed = new EventEmitter<void>();

  newTeacherId: number | null = null;
  saving = signal(false);
  error = signal<string | null>(null);

  constructor(private academicService: AcademicService) {}

  close(): void {
    if (!this.saving()) this.closed.emit();
  }

  save(): void {
    if (!this.newTeacherId) return;
    this.saving.set(true);
    this.error.set(null);
    this.academicService.reassignBatch(this.batchId, this.newTeacherId).subscribe({
      next: () => { this.saving.set(false); this.done.emit(); },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not reassign this batch.');
      },
    });
  }
}
