import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { forkJoin } from 'rxjs';
import { UsersService } from '../../../core/services/users.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, ManagedUser, Program, Teacher, TeacherAssignedBatch } from '../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';
import { UserFormModalComponent } from '../modals/user-form-modal.component';
import { AssignTeacherModalComponent } from '../modals/assign-teacher-modal.component';

/** User Management as a grid, with Create User in a popup. */
@Component({
  selector: 'app-admin-users',
  standalone: true,
  imports: [CommonModule, DataGridComponent, GridCellDirective, UserFormModalComponent, AssignTeacherModalComponent],
  templateUrl: './admin-users.component.html',
  styleUrl: './admin-users.component.scss',
})
export class AdminUsersComponent implements OnInit {
  users: ManagedUser[] = [];
  programs: Program[] = [];
  teachers: Teacher[] = [];
  /** Faculty accounts' batches, keyed by login email (the teacher record and the user share it). */
  private teacherByEmail = new Map<string, Teacher>();
  /** Teacher id being assigned programs/batches in the popup. */
  assigningTeacherId: number | null = null;
  private batchLabels = new Map<number, string>();
  loading = signal(true);

  createOpen = false;
  /** The user being edited in the popup. */
  editing: ManagedUser | null = null;
  error = signal<string | null>(null);
  successMessage = signal<string | null>(null);
  resettingUserId = signal<number | null>(null);

  readonly columns: GridColumn[] = [
    { key: 'name', label: 'Name', filterable: true, value: (u: ManagedUser) => `${u.first_name} ${u.last_name}`.trim() },
    { key: 'email', label: 'Email', filterable: true },
    { key: 'phone', label: 'Phone', filterable: true },
    { key: 'role_code', label: 'Role', filterable: true, value: (u: ManagedUser) => this.roleLabel(u.role_code) },
    { key: 'faculty_type', label: 'Faculty Type', filterable: true, value: (u: ManagedUser) => this.facultyTypeLabel(u.faculty_type) },
    { key: 'assigned', label: 'Assigned Programs & Batches', value: (u: ManagedUser) => this.assignedText(u) },
    { key: 'status', label: 'Status', filterable: true, value: (u: ManagedUser) => (u.is_active ? 'Active' : 'Inactive') },
    { key: 'actions', label: 'Actions', sortable: false, width: '300px' },
  ];

  constructor(
    private usersService: UsersService,
    private programsService: ProgramsService,
    private academicService: AcademicService,
  ) {}

  ngOnInit(): void {
    this.reload();
  }

  reload(): void {
    this.loading.set(true);
    forkJoin([
      this.usersService.list(),
      this.programsService.listPrograms(),
      this.academicService.listBatches(),
      this.academicService.listTeachers(),
    ]).subscribe(([users, programs, batches, teachers]: [ManagedUser[], Program[], Batch[], Teacher[]]) => {
      this.programs = programs;
      this.teachers = teachers;
      this.teacherByEmail = new Map(teachers.map((t) => [t.email.toLowerCase(), t]));
      this.batchLabels = new Map(batches.map((b) => [b.id, `${b.program_name} › ${b.name}`]));
      // Students have their own screen (Students); the Super Admin account is not listed. This list is for staff accounts.
      this.users = users.filter((u) => u.role_code !== 'student' && u.role_code !== 'super_admin');
      this.loading.set(false);
    });
  }

  /** The faculty record behind a user account, when there is one. */
  teacherOf(user: ManagedUser): Teacher | null {
    return user.role_code === 'teacher' ? (this.teacherByEmail.get(user.email.toLowerCase()) ?? null) : null;
  }

  /** The faculty member's batches grouped under their program: [{program, batches}]. */
  assignedGroups(user: ManagedUser): { program: string; batches: TeacherAssignedBatch[] }[] {
    const groups = new Map<number, { program: string; batches: TeacherAssignedBatch[] }>();
    for (const b of this.teacherOf(user)?.assigned_batches ?? []) {
      if (!groups.has(b.program_id)) groups.set(b.program_id, { program: b.program_name, batches: [] });
      groups.get(b.program_id)!.batches.push(b);
    }
    return [...groups.values()];
  }

  assignedText(user: ManagedUser): string {
    return this.assignedGroups(user).map((g) => `${g.program}: ${g.batches.map((b) => b.name).join(', ')}`).join('; ');
  }

  assignedBatchCount(user: ManagedUser): number {
    return this.teacherOf(user)?.assigned_batches.length ?? 0;
  }

  /** Only Faculty and TPA accounts are managed here. */
  canEdit(user: ManagedUser): boolean {
    return ['teacher', 'tpa'].includes(user.role_code);
  }

  onUserUpdated(name: string): void {
    this.successMessage.set(`${name} was updated.`);
    this.reload();
  }

  /** Permanent / Guest for faculty; blank for every other role. */
  facultyTypeLabel(type: string | null | undefined): string {
    return type === 'guest' ? 'Guest' : type === 'permanent' ? 'Permanent' : '';
  }

  roleLabel(code: string): string {
    return code === 'teacher' ? 'Faculty' : code.replace(/_/g, ' ');
  }

  batchLabel(user: ManagedUser): string {
    return user.batch_id ? (this.batchLabels.get(user.batch_id) ?? `Batch #${user.batch_id}`) : '';
  }

  onUserCreated(): void {
    this.successMessage.set(null);
    this.reload();
  }

  resetPassword(user: ManagedUser): void {
    this.resettingUserId.set(user.id);
    this.error.set(null);
    this.successMessage.set(null);
    this.usersService.resetPassword(user.id).subscribe({
      next: (res) => {
        this.resettingUserId.set(null);
        const emailNote = res.email_sent
          ? `It was also emailed to ${user.email}.`
          : `Email isn't configured yet, so it wasn't emailed.`;
        this.successMessage.set(
          `Password reset for ${user.first_name} ${user.last_name}. New temporary password: ${res.temporary_password} — ${emailNote}`,
        );
      },
      error: (err) => {
        this.resettingUserId.set(null);
        this.error.set(err?.error?.detail?.message ?? 'Could not reset this password.');
      },
    });
  }
}
