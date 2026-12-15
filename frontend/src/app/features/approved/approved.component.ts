import { Component, HostBinding, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { StudentService } from '../../core/services/student.service';
import { ResumeService } from '../../core/services/resume.service';
import { ExcelService } from '../../core/services/excel.service';
import { GeneratedResume, StudentDirectoryEntry } from '../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../shared/data-grid/data-grid.component';
import { CvPreviewModalComponent } from '../resume/cv-preview-modal/cv-preview-modal.component';

/** Verified student resumes and portfolios as a grid (column filters, sorting, paging, Excel export).
 * "View CV" opens the same designed resume popup the student sees, with the PDF download. */
@Component({
  selector: 'app-approved',
  standalone: true,
  imports: [CommonModule, DataGridComponent, GridCellDirective, CvPreviewModalComponent],
  templateUrl: './approved.component.html',
  styleUrl: './approved.component.scss',
})
export class ApprovedComponent implements OnInit {
  // Activates the zip prototype's :where(.approved-page) stat-card rules.
  @HostBinding('class.approved-page') readonly approvedPageClass = true;

  rows: StudentDirectoryEntry[] = [];
  approvedCount = 0;
  pendingCount = 0;
  loading = signal(true);
  exporting = signal(false);

  /** The resume shown in the popup, with whose it is. */
  viewing: { resume: GeneratedResume; student: StudentDirectoryEntry } | null = null;

  readonly columns: GridColumn[] = [
    { key: 'name', label: 'Student', filterable: true, value: (s: StudentDirectoryEntry) => this.fullName(s) },
    { key: 'student_code', label: 'Student ID', filterable: true },
    { key: 'email', label: 'Email', filterable: true },
    { key: 'phone', label: 'Phone', filterable: true },
    { key: 'program_name', label: 'Program', filterable: true },
    { key: 'batch_name', label: 'Batch', filterable: true },
    { key: 'linkedin_url', label: 'LinkedIn' },
    { key: 'approval_status', label: 'Status', filterable: true, value: (s: StudentDirectoryEntry) => this.statusLabel(s.approval_status) },
    { key: 'resume_status', label: 'Resume', filterable: true },
    { key: 'actions', label: 'Actions', sortable: false, width: '120px' },
  ];

  constructor(
    private studentService: StudentService,
    private resumeService: ResumeService,
    private excel: ExcelService,
  ) {}

  ngOnInit(): void {
    this.studentService.getDirectory({ all: true }).subscribe({
      next: (res) => {
        this.rows = res.items ?? [];
        this.approvedCount = res.approved_count ?? 0;
        this.pendingCount = res.pending_count ?? 0;
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  fullName(s: StudentDirectoryEntry): string {
    return `${s.first_name} ${s.last_name}`.trim();
  }

  statusLabel(status: string): string {
    return status.replace(/_/g, ' ');
  }

  targetRoles(entry: StudentDirectoryEntry): string {
    return entry.target_job_roles?.length ? entry.target_job_roles.join(', ') : '';
  }

  /** The student's ATS resume, opened in the designed popup (with PDF download). */
  viewCv(student: StudentDirectoryEntry): void {
    if (student.resume_pdf) this.viewing = { resume: student.resume_pdf, student };
  }

  closeCv(): void {
    this.viewing = null;
  }

  /** Websites are already public (/media) — opened directly in a new tab. */
  viewPortfolio(student: StudentDirectoryEntry): void {
    const site = student.resume_website;
    if (site?.public_url) window.open(this.resumeService.publicWebsiteUrl(site.public_url), '_blank', 'noopener');
  }

  /** Every field the system has on each student, so the sheet a placement officer hands off to a
   * company never has to be cross-checked against the app afterward. */
  async exportMaster(): Promise<void> {
    this.exporting.set(true);
    const yn = (v: boolean) => (v ? 'Yes' : 'No');
    const header = [
      'Student ID', 'First Name', 'Last Name', 'Gender', 'Email', 'Phone',
      'Program', 'Batch', 'City', 'State', 'Country',
      'LinkedIn URL', 'LinkedIn Verified', 'Portfolio URL', 'GitHub', 'YouTube', 'ArtStation', 'Behance',
      'Professional Summary', 'Target Job Roles',
      'Preferred Locations', 'Work Mode', 'Employment Type', 'Expected Salary',
      'Willing To Relocate', 'Notice Period', 'Open To Internship', 'Open To Full Time',
      'Approval Status', 'Submitted At', 'Resume Status', 'ATS PDF Resume Link', 'Resume Website Link',
    ];
    const data = this.rows.map((s) => [
      s.student_code, s.first_name, s.last_name, s.gender, s.email, s.phone,
      s.program_name, s.batch_name, s.city, s.state, s.country,
      s.linkedin_url, yn(!!s.linkedin_verified), s.portfolio_url, s.github_url, s.youtube_url, s.artstation_url, s.behance_url,
      s.professional_summary, (s.target_job_roles ?? []).join(', '),
      s.preferred_locations, s.work_mode, s.employment_type, s.expected_salary,
      yn(s.willing_to_relocate), s.notice_period, yn(s.open_to_internship), yn(s.open_to_full_time),
      this.statusLabel(s.approval_status), s.submitted_at, s.resume_status,
      // The PDF link is an authenticated app route; the website link is the one an outside recruiter can open.
      s.resume_pdf?.download_url ? this.resumeService.absoluteDownloadUrl(s.resume_pdf.download_url) : '',
      s.resume_website?.public_url ? this.resumeService.publicWebsiteUrl(s.resume_website.public_url) : '',
    ]);
    try {
      await this.excel.download('approved-students-master', header, data);
    } finally {
      this.exporting.set(false);
    }
  }
}
