import { Component, EventEmitter, Input, OnInit, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { UsersService } from '../../../core/services/users.service';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, Program, StudentProfile } from '../../../core/models/domain.models';

/** Add Student / Edit Student popup (same form): Add creates the student's login and enrols them in a batch in one
 * step; Edit (when a `student` is passed) changes the same details and can move them to another program or batch.
 * Opened against a known batch (from the Batches grid) it just asks for the student's details;
 * opened without one (from the Students screen) it also asks which program and batch. */
@Component({
  selector: 'app-add-student-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="app-modal add-student-layer" (click)="close()" role="dialog" aria-modal="true" aria-labelledby="addStudentTitle">
      <div class="app-modal-panel" (click)="$event.stopPropagation()">
        <header class="app-modal-head">
          <div>
            <h2 id="addStudentTitle">{{ student ? 'Edit Student' : 'Add Student' }}</h2>
            <!-- <p *ngIf="batch">{{ batch.program_name }} &rsaquo; <strong>{{ batch.name }}</strong></p>
            <p *ngIf="!batch">Choose the program and batch, then enter the student's details.</p> -->
          </div>
          <button type="button" class="app-modal-close" (click)="close()" aria-label="Close">&times;</button>
        </header>

        <div class="app-modal-body" *ngIf="!result(); else created">
          <div class="modal-grid">
            <ng-container *ngIf="!batch || student">
              <label class="field">
                <span class="form-label">Program <span class="required">*</span></span>
                <select class="form-select" [(ngModel)]="programId" (ngModelChange)="onProgramChange()" name="program">
                  <option [ngValue]="null">&mdash; Select program &mdash;</option>
                  <option *ngFor="let p of programs" [ngValue]="p.id">{{ p.name }}</option>
                </select>
              </label>
              <label class="field">
                <span class="form-label">Batch <span class="required">*</span></span>
                <select class="form-select" [(ngModel)]="batchId" [disabled]="!programId" name="batch">
                  <option [ngValue]="null">{{ programId ? '— Select batch —' : 'Select a program first' }}</option>
                  <option *ngFor="let b of batches" [ngValue]="b.id">{{ b.name }}</option>
                </select>
              </label>
            </ng-container>
            <label class="field span-2">
              <span class="form-label">Student ID <span class="required">*</span></span>
              <input class="form-control" type="text" maxlength="40" [(ngModel)]="draft.student_code" name="studentCode" placeholder="e.g. IICT2026-0042" />
            </label>
            <label class="field">
              <span class="form-label">First Name <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.first_name" name="first" />
            </label>
            <label class="field">
              <span class="form-label">Last Name <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.last_name" name="last" />
            </label>
            <label class="field span-2">
              <span class="form-label">Email <span class="required">*</span></span>
              <input class="form-control" type="email" [(ngModel)]="draft.email" name="email" />
            </label>
            <label class="field span-2">
              <span class="form-label">Phone <span class="required">*</span></span>
              <input class="form-control" type="tel" [(ngModel)]="draft.phone" name="phone" maxlength  = "11" onkeypress="return event.charCode >= 48 && event.charCode <= 57 || event.charCode <= 8 || event.charCode<=9 || event.charCode <=13"/>
              <p class="error-text mt-2 mb-0" *ngIf="!checkValidPhone">{{ 'Phone number should be of 10 digits' }}</p>
            </label>
          </div>
          <p class="muted small mt-2 mb-0" *ngIf="!student">The student is enrolled in the batch and gets a temporary password to sign in with.</p>
          <p class="muted small mt-2 mb-0" *ngIf="student">Changing the email changes what the student signs in with. Their password stays the same.</p>
          <p class="error-text mt-2 mb-0" *ngIf="error()">{{ error() }}</p>
        </div>

        <ng-template #created>
          <div class="app-modal-body">
            <p class="success-text mb-2"><strong>{{ result()!.name }}</strong> was added to {{ result()!.batchName }}.</p>
            <div class="temp-password">
              <span class="form-label">Temporary password</span>
              <code>{{ result()!.password }}</code>
            </div>
            <p class="muted small mt-2 mb-0">{{ result()!.emailNote }}</p>
          </div>
        </ng-template>

        <footer class="app-modal-foot">
          <ng-container *ngIf="!result(); else doneButtons">
            <button type="button" class="btn" (click)="close()" [disabled]="saving()">Cancel</button>
            <button type="button" class="btn-common" (click)="save()" [disabled]="saving() || !canSave">
              {{ saving() ? (student ? 'Saving…' : 'Adding…') : (student ? 'Save changes' : 'Add student') }}
            </button>
          </ng-container>
          <ng-template #doneButtons>
            <button type="button" class="btn" (click)="addAnother()">Add another</button>
            <button type="button" class="btn btn-primary primary" (click)="close()">Done</button>
          </ng-template>
        </footer>
      </div>
    </div>
  `,
  styles: [`
    .add-student-layer { z-index: 1070; }
    .temp-password { display: flex; align-items: center; gap: 10px; padding: 8px 12px; background: #f4f5f7; border-radius: 3px; }
    .temp-password .form-label { margin: 0; }
    .temp-password code { font-size: 14px; font-weight: 600; color: #172b4d; user-select: all; }
  `],
})
export class AddStudentModalComponent implements OnInit {
  /** A fixed batch (from the Batches grid). Leave unset to let the admin pick a program and batch. */
  @Input() batch: Batch | null = null;
  /** For the program picker when no batch is fixed. */
  @Input() programs: Program[] = [];
  /** Pre-selects the program / batch pickers (e.g. from the Students screen's filters). */
  @Input() initialProgramId: number | null = null;
  @Input() initialBatchId: number | null = null;
  /** Set to edit an existing student instead of adding one. */
  @Input() student: StudentProfile | null = null;
  /** Fires after each student is created, so the list behind can refresh. */
  @Output() created = new EventEmitter<void>();
  /** Fires after an edit is saved. */
  @Output() updated = new EventEmitter<string>();
  @Output() closed = new EventEmitter<void>();

  draft = { student_code: '', first_name: '', last_name: '', email: '', phone: '' };
  programId: number | null = null;
  batchId: number | null = null;
  batches: Batch[] = [];
  saving = signal(false);
  error = signal<string | null>(null);
  result = signal<{ name: string; batchName: string; password: string; emailNote: string } | null>(null);

  constructor(private usersService: UsersService, private academicService: AcademicService) { }

  ngOnInit(): void {
    const st = this.student;
    if (st) {
      this.draft = {
        student_code: st.student_code ?? '', first_name: st.first_name ?? '', last_name: st.last_name ?? '',
        email: st.email ?? '', phone: st.phone ?? '',
      };
      this.programId = st.program_id;
      this.batchId = st.batch_id;
      // Every batch of the program (not just active ones): the student's own batch may be inactive.
      if (st.program_id) this.academicService.listBatches({ programId: st.program_id }).subscribe((b) => (this.batches = b));
      return;
    }
    if (this.batch) return;
    this.programId = this.initialProgramId;
    if (this.programId) {
      this.academicService.listBatches({ programId: this.programId, status: 'active' }).subscribe((b) => {
        this.batches = b;
        if (this.initialBatchId && b.some((x) => x.id === this.initialBatchId)) this.batchId = this.initialBatchId;
      });
    }
  }

  onProgramChange(): void {
    this.batchId = null;
    this.batches = [];
    if (this.programId) {
      this.academicService.listBatches({ programId: this.programId, ...(this.student ? {} : { status: 'active' as const }) }).subscribe((b) => (this.batches = b));
    }
  }

  get canSave(): boolean {
    const d = this.draft;
    const basics = !!(d.student_code.trim() && d.first_name.trim() && d.last_name.trim() && d.email.trim() && d.phone.trim() && d.phone.length === 10);
    return basics && (!!this.batch || (!!this.programId && !!this.batchId));
  }

  get checkValidPhone(): boolean {
    const d = this.draft;
    if (!d.phone.trim()) {
      return true;
    }
    if (d.phone.length !== 10) {
      return false;
    }
    return true;
  }

  close(): void {
    if (!this.saving()) this.closed.emit();
  }

  private saveEdit(): void {
    const d = this.draft;
    this.saving.set(true);
    this.error.set(null);
    this.usersService.update(this.student!.user_id!, {
      first_name: d.first_name.trim(), last_name: d.last_name.trim(), email: d.email.trim(), phone: d.phone.trim(),
      student_code: d.student_code.trim(), program_id: this.programId, batch_id: this.batchId,
    }).subscribe({
      next: (u) => {
        this.saving.set(false);
        this.updated.emit(`${u.first_name} ${u.last_name}`.trim());
        this.closed.emit();
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not save this student.');
      },
    });
  }

  addAnother(): void {
    this.draft = { student_code: '', first_name: '', last_name: '', email: '', phone: '' };
    this.result.set(null);
    this.error.set(null);
  }

  save(): void {
    if (this.student) return this.saveEdit();
    const programId = this.batch?.program_id ?? this.programId!;
    const batchId = this.batch?.id ?? this.batchId!;
    const batchName = this.batch?.name ?? this.batches.find((b) => b.id === batchId)?.name ?? 'the batch';
    this.saving.set(true);
    this.error.set(null);
    this.usersService.create({ ...this.draft, student_code: this.draft.student_code.trim(), role_code: 'student', program_id: programId, batch_id: batchId }).subscribe({
      next: (res) => {
        this.saving.set(false);
        this.result.set({
          name: `${res.user.first_name} ${res.user.last_name}`,
          batchName,
          password: res.temporary_password,
          emailNote: res.welcome_email_sent
            ? `A welcome email was also sent to ${res.user.email}.`
            : "Email isn't configured, so no welcome email was sent — give the student this password directly.",
        });
        this.created.emit();
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not add this student.');
      },
    });
  }
}
