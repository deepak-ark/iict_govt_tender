import { Component, EventEmitter, Input, OnInit, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { UsersService } from '../../../core/services/users.service';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, ManagedUser, Program, UserCreatePayload } from '../../../core/models/domain.models';

const EMPTY_DRAFT: UserCreatePayload = {
  first_name: '', last_name: '', email: '', phone: '', role_code: 'teacher', program_id: null, batch_id: null,
  faculty_type: 'permanent',
};

/** Create / Edit User popup. New accounts here are Faculty or TPA — students are added from the Students
 * screen. Editing works for all three roles (a student's programme and batch included). After creating
 * it shows the temporary password, since that's the only time the admin can see it. Editing
 * changes name, email, phone, status and — for a student — programme and batch (not the role). */
@Component({
  selector: 'app-user-form-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="app-modal" (click)="close()" role="dialog" aria-modal="true" aria-labelledby="userFormTitle">
      <div class="app-modal-panel" (click)="$event.stopPropagation()">
        <header class="app-modal-head">
          <div>
            <h2 id="userFormTitle">{{ user ? 'Edit User' : 'Create User' }}</h2>
            <p>{{ user ? 'Update this ' + roleName + ' account.' : 'Create a Faculty or TPA account. Students are added from the Students screen.' }}</p>
          </div>
          <button type="button" class="app-modal-close" (click)="close()" aria-label="Close">&times;</button>
        </header>

        <div class="app-modal-body" *ngIf="!result(); else created">
          <div class="modal-grid">
            <label class="field">
              <span class="form-label">First Name <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.first_name" name="first" />
            </label>
            <label class="field">
              <span class="form-label">Last Name <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.last_name" name="last" />
            </label>
            <label class="field">
              <span class="form-label">Email ID <span class="required">*</span></span>
              <input class="form-control" type="email" [(ngModel)]="draft.email" name="email" />
            </label>
            <label class="field">
              <span class="form-label">Contact Number <span class="required">*</span></span>
              <input class="form-control" type="tel" [(ngModel)]="draft.phone" name="phone"  maxlength  = "11" onkeypress="return event.charCode >= 48 && event.charCode <= 57 || event.charCode <= 8 || event.charCode<=9 || event.charCode <=13"/>
              <p class="error-text mt-2 mb-0" *ngIf="!checkValidPhone">{{ 'Phone number should be of 10 digits' }}</p>
            </label>
            <label class="field span-2">
              <span class="form-label">User Role <span class="required">*</span></span>
              <select class="form-select" [(ngModel)]="draft.role_code" (ngModelChange)="onRoleChange()" name="role" [disabled]="!!user">
                <option value="student" *ngIf="user">Student</option>
                <option value="teacher">Faculty</option>
                <option value="tpa">TPA</option>
              </select>
            </label>
            <label class="field span-2" *ngIf="draft.role_code === 'teacher'">
              <span class="form-label">Faculty Type <span class="required">*</span></span>
              <select class="form-select" [(ngModel)]="draft.faculty_type" name="facultyType">
                <option value="permanent">Permanent</option>
                <option value="guest">Guest</option>
              </select>
            </label>
            <label class="field span-2" *ngIf="user">
              <span class="form-label">Status</span>
              <select class="form-select" [(ngModel)]="isActive" name="status">
                <option [ngValue]="true">Active</option>
                <option [ngValue]="false">Inactive (cannot sign in)</option>
              </select>
            </label>
            <label class="field span-2" *ngIf="user && draft.role_code === 'student'">
              <span class="form-label">Student ID <span class="required">*</span></span>
              <input class="form-control" type="text" maxlength="40" [(ngModel)]="studentCode" name="studentCode" />
            </label>
            <ng-container *ngIf="draft.role_code === 'student'">
              <label class="field">
                <span class="form-label">Program <span class="required">*</span></span>
                <select class="form-select" [(ngModel)]="draft.program_id" (ngModelChange)="onProgramChange()" name="program">
                  <option [ngValue]="null">&mdash; Select program &mdash;</option>
                  <option *ngFor="let p of programs" [ngValue]="p.id">{{ p.name }}</option>
                </select>
              </label>
              <label class="field">
                <span class="form-label">Batch <span class="required">*</span></span>
                <select class="form-select" [(ngModel)]="draft.batch_id" [disabled]="!draft.program_id" name="batch">
                  <option [ngValue]="null">{{ draft.program_id ? '— Select batch —' : 'Select a program first' }}</option>
                  <option *ngFor="let b of batches" [ngValue]="b.id">{{ b.name }}</option>
                </select>
              </label>
            </ng-container>
          </div>
          <p class="error-text mt-2 mb-0" *ngIf="error()">{{ error() }}</p>
        </div>

        <ng-template #created>
          <div class="app-modal-body">
            <p class="success-text mb-2"><strong>{{ result()!.name }}</strong> was created.</p>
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
            <button type="button" class="btn btn-primary primary" (click)="save()" [disabled]="saving() || !canSave">
              {{ saving() ? (user ? 'Saving…' : 'Creating…') : (user ? 'Save changes' : 'Create user') }}
            </button>
          </ng-container>
          <ng-template #doneButtons>
            <button type="button" class="btn" (click)="createAnother()">Create another</button>
            <button type="button" class="btn btn-primary primary" (click)="close()">Done</button>
          </ng-template>
        </footer>
      </div>
    </div>
  `,
  styles: [`
    .temp-password { display: flex; align-items: center; gap: 10px; padding: 8px 12px; background: #f4f5f7; border-radius: 3px; }
    .temp-password .form-label { margin: 0; }
    .temp-password code { font-size: 14px; font-weight: 600; color: #172b4d; user-select: all; }
  `],
})
export class UserFormModalComponent implements OnInit {
  @Input() programs: Program[] = [];
  /** Set to edit an existing user instead of creating one. */
  @Input() user: ManagedUser | null = null;
  /** Fires after each user is created, so the grid behind can refresh. */
  @Output() created = new EventEmitter<void>();
  /** Fires after an edit is saved (the popup then closes itself). */
  @Output() updated = new EventEmitter<string>();
  @Output() closed = new EventEmitter<void>();

  draft: UserCreatePayload = { ...EMPTY_DRAFT };
  batches: Batch[] = [];
  isActive = true;
  studentCode = '';
  saving = signal(false);
  error = signal<string | null>(null);
  result = signal<{ name: string; password: string; emailNote: string } | null>(null);

  constructor(private usersService: UsersService, private academicService: AcademicService) { }

  ngOnInit(): void {
    const u = this.user;
    if (!u) return;
    this.draft = {
      first_name: u.first_name, last_name: u.last_name, email: u.email, phone: u.phone ?? '',
      role_code: u.role_code, program_id: u.program_id, batch_id: u.batch_id,
      faculty_type: u.faculty_type ?? 'permanent',
    };
    this.isActive = u.is_active;
    this.studentCode = u.student_code ?? '';
    // Every batch of the programme, not just active ones: the student's current batch may be inactive.
    if (u.program_id) this.academicService.listBatches({ programId: u.program_id }).subscribe((b) => (this.batches = b));
  }

  get roleName(): string {
    return this.draft.role_code === 'teacher' ? 'Faculty' : this.draft.role_code === 'tpa' ? 'TPA' : 'Student';
  }

  get canSave(): boolean {
    const d = this.draft;
    const basics = !!(d.first_name.trim() && d.last_name.trim() && d.email.trim() && d.phone.trim() && this.checkValidPhone);
    return basics && (d.role_code !== 'student' || (!!d.program_id && !!d.batch_id));
  }

  get checkValidPhone(): boolean {
    const d = this.draft;
    if (!d.phone.trim()) {
      return true;
    }
    if (d.phone.trim().length !== 10) {
      return false;
    }
    return true;
  }

  onProgramChange(): void {
    this.draft.batch_id = null;
    this.batches = [];
    if (this.draft.program_id) {
      this.academicService
        .listBatches({ programId: this.draft.program_id, ...(this.user ? {} : { status: 'active' as const }) })
        .subscribe((b) => (this.batches = b));
    }
  }

  onRoleChange(): void {
    this.draft.program_id = null;
    this.draft.batch_id = null;
    this.batches = [];
  }

  close(): void {
    if (!this.saving()) this.closed.emit();
  }

  createAnother(): void {
    this.draft = { ...EMPTY_DRAFT };
    this.batches = [];
    this.result.set(null);
    this.error.set(null);
  }

  save(): void {
    if (this.user) return this.saveEdit();
    this.saving.set(true);
    this.error.set(null);
    this.usersService.create(this.draft).subscribe({
      next: (res) => {
        this.saving.set(false);
        this.result.set({
          name: `${res.user.first_name} ${res.user.last_name}`,
          password: res.temporary_password,
          emailNote: res.welcome_email_sent
            ? `A welcome email was also sent to ${res.user.email}.`
            : "Email isn't configured, so no welcome email was sent — give the user this password directly.",
        });
        this.created.emit();
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not create this user.');
      },
    });
  }

  private saveEdit(): void {
    const d = this.draft;
    this.saving.set(true);
    this.error.set(null);
    this.usersService.update(this.user!.id, {
      first_name: d.first_name.trim(), last_name: d.last_name.trim(), email: d.email.trim(), phone: d.phone.trim(),
      is_active: this.isActive,
      ...(d.role_code === 'teacher' ? { faculty_type: d.faculty_type ?? 'permanent' } : {}),
      ...(d.role_code === 'student' ? { program_id: d.program_id, batch_id: d.batch_id, student_code: this.studentCode.trim() } : {}),
    }).subscribe({
      next: (u) => {
        this.saving.set(false);
        this.updated.emit(`${u.first_name} ${u.last_name}`.trim());
        this.closed.emit();
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not save these changes.');
      },
    });
  }
}
