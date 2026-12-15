import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import Swal from 'sweetalert2';
import { FormsModule } from '@angular/forms';
import { StudentService } from '../../../core/services/student.service';
import { ApprovalsService } from '../../../core/services/approvals.service';
import { FacultyService } from '../../../core/services/faculty.service';
import { ResumeService } from '../../../core/services/resume.service';
import { AuthService } from '../../../core/services/auth.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { AcademicService } from '../../../core/services/academic.service';
import { UsersService } from '../../../core/services/users.service';
import {
  Batch, FacultyDashboard, GeneratedResume, Program, StudentFullDetail, StudentProfile,
} from '../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';
import { BulkField, BulkUploadModalComponent } from '../../../shared/bulk-upload/bulk-upload-modal.component';
import { AddStudentModalComponent } from '../../admin/modals/add-student-modal.component';
import { StudentDetailComponent } from '../../../shared/student-detail/student-detail.component';
import { CvPreviewModalComponent } from '../../resume/cv-preview-modal/cv-preview-modal.component';

@Component({
  selector: 'app-faculty-students',
  standalone: true,
  imports: [CommonModule, FormsModule, DataGridComponent, GridCellDirective, BulkUploadModalComponent, AddStudentModalComponent, StudentDetailComponent, CvPreviewModalComponent],
  templateUrl: './faculty-students.component.html',
  styleUrl: './faculty-students.component.scss',
})
export class FacultyStudentsComponent implements OnInit {
  /** Only set for faculty: the programs and batches they teach, used to narrow the filters. */
  dashboard: FacultyDashboard | null = null;
  programs: Program[] = [];
  allBatches: Batch[] = [];
  students: StudentProfile[] = [];
  loading = signal(true);

  filterProgramId: number | null = null;
  filterBatchId: number | null = null;

  selected: StudentProfile | null = null;
  detail: StudentFullDetail | null = null;

  /** The ATS resume open in the shared CV popup. */
  cvResume: GeneratedResume | null = null;

  addOpen = false;
  /** The student being edited in the popup. */
  editing: StudentProfile | null = null;
  notice = signal<string | null>(null);
  bulkOpen = false;

  readonly columns: GridColumn[] = [
    { key: 'name', label: 'Name', filterable: true, value: (s: StudentProfile) => `${s.first_name} ${s.last_name}`.trim() },
    { key: 'student_code', label: 'Student ID', filterable: true },
    { key: 'program', label: 'Program', filterable: true, value: (s: StudentProfile) => this.programName(s.program_id) },
    { key: 'batch', label: 'Batch', filterable: true, value: (s: StudentProfile) => this.batchName(s.batch_id) },
    { key: 'email', label: 'Email', filterable: true, value: (s: StudentProfile) => s.email || s.professional_email || '' },
    { key: 'phone', label: 'Phone', filterable: true },
    { key: 'approval_status', label: 'Status', filterable: true, value: (s: StudentProfile) => this.statusLabel(s.approval_status) },
    { key: 'actions', label: 'Action', sortable: false, width: '300px' },
  ];

  constructor(
    private studentService: StudentService,
    private approvalsService: ApprovalsService,
    private facultyService: FacultyService,
    private resumeService: ResumeService,
    private auth: AuthService,
    private programsService: ProgramsService,
    private academicService: AcademicService,
    private usersService: UsersService,
  ) {}

  ngOnInit(): void {
    this.programsService.listPrograms().subscribe((p) => (this.programs = p));
    this.academicService.listBatches().subscribe((b) => (this.allBatches = b));
    // Faculty only: their own programs/batches narrow the filters. Admins/TPAs have no teacher profile, so this just fails quietly.
    this.facultyService.getDashboard().subscribe({ next: (d) => (this.dashboard = d), error: () => undefined });
    this.load();
  }

  /** Adding and bulk-uploading students is for admins (the same people who can create accounts). */
  get canManage(): boolean {
    return this.auth.hasRole('super_admin', 'admin');
  }

  get programOptions(): { id: number; name: string }[] {
    return this.dashboard
      ? this.dashboard.assigned_programs.map((p) => ({ id: p.program_id, name: p.program_name }))
      : this.programs.map((p) => ({ id: p.id, name: p.name }));
  }

  get batchOptions(): { id: number; name: string }[] {
    if (this.dashboard) {
      return this.dashboard.assigned_batches
        .filter((b) => !this.filterProgramId || b.program_id === this.filterProgramId)
        .map((b) => ({ id: b.batch_id, name: b.batch_name }));
    }
    return this.allBatches
      .filter((b) => !this.filterProgramId || b.program_id === this.filterProgramId)
      .map((b) => ({ id: b.id, name: b.name }));
  }

  onProgramFilterChange(): void {
    this.filterBatchId = null;
    this.load();
  }

  load(): void {
    this.loading.set(true);
    const params: { program_id?: number; batch_id?: number } = {};
    if (this.filterProgramId) params.program_id = this.filterProgramId;
    if (this.filterBatchId) params.batch_id = this.filterBatchId;
    this.studentService.listStudents(params).subscribe((s) => {
      this.students = s;
      this.loading.set(false);
    });
  }

  programName(programId: number | null): string {
    return this.programs.find((p) => p.id === programId)?.name
      ?? this.dashboard?.assigned_programs.find((p) => p.program_id === programId)?.program_name ?? '';
  }

  batchName(batchId: number | null): string {
    return this.allBatches.find((b) => b.id === batchId)?.name
      ?? this.dashboard?.assigned_batches.find((b) => b.batch_id === batchId)?.batch_name ?? '';
  }

  statusLabel(status: string): string {
    if (status === 'changes_requested') return 'Resubmit Required';
    return status.replace(/_/g, ' ');
  }

  // ---- bulk upload: into the filtered batch if one is chosen, otherwise by program / batch codes in the sheet ----

  get bulkFields(): BulkField[] {
    const base: BulkField[] = [
      { header: 'Student ID', key: 'student_code', required: true, aliases: ['Student Code', 'Enrollment No'], sample: 'IICT2026-0042' },
      { header: 'First Name', key: 'first_name', required: true, sample: 'Asha' },
      { header: 'Last Name', key: 'last_name', required: true, sample: 'Verma' },
      { header: 'Email', key: 'email', required: true, sample: 'asha.verma@example.com' },
      { header: 'Phone', key: 'phone', required: true, sample: '9876543210' },
    ];
    if (this.filterBatchId) return base;
    return [
      ...base,
      { header: 'Program Code', key: 'program_code', required: true, aliases: ['Program'], sample: 'UG-GAME' },
      { header: 'Batch Code', key: 'batch_code', required: true, aliases: ['Batch'], sample: 'IICT-GAME-2027-04' },
    ];
  }

  get bulkNote(): string {
    return this.filterBatchId
      ? `Every student in the file is enrolled in ${this.batchName(this.filterBatchId)} (the batch selected in the filter).`
      : 'Program Code and Batch Code must match an existing program and one of its batches. Tip: pick a batch in the filter first to skip those two columns.';
  }

  readonly sendBulk = (rows: Record<string, string>[], options: { sendEmails: boolean }) =>
    this.usersService.bulkUploadStudents(rows, { batchId: this.filterBatchId ?? undefined, sendEmails: options.sendEmails });

  /** Admin and Faculty can issue a new temporary password for a student from the list. */
  get canResetPassword(): boolean {
    return this.auth.hasRole('super_admin', 'admin', 'teacher');
  }

  async resetPassword(student: StudentProfile): Promise<void> {
    const name = `${student.first_name} ${student.last_name}`.trim();
    const ok = await Swal.fire({
      icon: 'question',
      title: 'Reset password?',
      html: `A new temporary password will be created for <b>${this.esc(name)}</b> and emailed to them. Their current password stops working.`,
      showCancelButton: true,
      confirmButtonText: 'Reset password',
      confirmButtonColor: '#6d28d9',
    });
    if (!ok.isConfirmed) return;
    this.usersService.resetStudentPassword(student.id).subscribe({
      next: (res) => {
        Swal.fire({
          icon: 'success',
          title: 'Password reset',
          html: `<p style="margin:0 0 10px">New temporary password for <b>${this.esc(name)}</b>:</p>
                 <code style="display:inline-block;padding:8px 16px;border-radius:6px;background:#f1ebfd;color:#4b1fa8;font-size:18px;font-weight:700;letter-spacing:.04em">${this.esc(res.temporary_password)}</code>
                 <p style="margin:12px 0 0;font-size:13px;color:#6b778c">${res.email_sent ? 'It was also emailed to the student.' : 'Email is not configured, so it was not emailed - share this password with the student.'}</p>`,
          confirmButtonColor: '#6d28d9',
        });
      },
      error: (err) => {
        Swal.fire({ icon: 'error', title: 'Could not reset the password', text: err?.error?.detail?.message ?? 'Please try again.', confirmButtonColor: '#6d28d9' });
      },
    });
  }

  private esc(value: string): string {
    return value.replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch] as string));
  }

  onStudentUpdated(name: string): void {
    this.notice.set(`${name} was updated.`);
    this.load();
  }

  view(student: StudentProfile): void {
    this.selected = student;
    this.detail = null;
    this.approvalsService.getStudentFullDetail(student.id).subscribe((d) => (this.detail = d));
  }

  closeDetail(): void {
    this.selected = null;
    this.detail = null;
    this.cvResume = null;
  }

  initials(student: StudentProfile): string {
    return `${student.first_name?.[0] ?? ''}${student.last_name?.[0] ?? ''}`.toUpperCase();
  }

  /** Websites are already public (/media) and open in a new tab; an ATS resume opens in the shared CV popup. */
  viewGeneratedResume(row: GeneratedResume): void {
    if (row.kind === 'website') {
      window.open(this.resumeService.publicWebsiteUrl(row.public_url!), '_blank', 'noopener');
      return;
    }
    this.cvResume = row;
  }

  downloadGeneratedResume(row: GeneratedResume): void {
    if (!row.download_url) return;
    this.resumeService.downloadByUrl(row.download_url).subscribe((blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${row.template_code}-resume.${row.kind === 'pdf' ? 'pdf' : 'html'}`;
      a.click();
      URL.revokeObjectURL(url);
    });
  }
}
