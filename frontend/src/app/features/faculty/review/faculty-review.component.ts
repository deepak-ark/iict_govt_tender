import { Component, HostBinding, OnInit, signal } from '@angular/core';
import { CommonModule, DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import { ApprovalsService } from '../../../core/services/approvals.service';
import { FacultyService } from '../../../core/services/faculty.service';
import { ResumeService } from '../../../core/services/resume.service';
import {
  ApprovalHistoryEntry, ApprovalItem, FacultyDashboard, GeneratedResume, StudentFullDetail,
} from '../../../core/models/domain.models';
import { CvPreviewModalComponent } from '../../resume/cv-preview-modal/cv-preview-modal.component';
import { StudentDetailComponent } from '../../../shared/student-detail/student-detail.component';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../shared/data-grid/data-grid.component';
import { istMonthLabel } from '../../../core/utils/ist';

type Tab = 'all' | 'pending' | 'history';

@Component({
  selector: 'app-faculty-review',
  standalone: true,
  imports: [CommonModule, FormsModule, DataGridComponent, GridCellDirective, CvPreviewModalComponent, StudentDetailComponent],
  providers: [DatePipe],
  templateUrl: './faculty-review.component.html',
  styleUrl: './faculty-review.component.scss',
})
export class FacultyReviewComponent implements OnInit {
  // Activates the iict-student.zip prototype's :where(.faculty-page) rules
  // (review-layout, workflow, approval-actions button colors, …) verbatim.
  @HostBinding('class.faculty-page') readonly facultyPageClass = true;

  dashboard: FacultyDashboard | null = null;

  /** Everything by default: pending and reviewed submissions side by side in one list. */
  tab: Tab = 'all';
  pending: ApprovalItem[] = [];
  reviewed: ApprovalItem[] = [];
  loading = signal(true);
  /** Shown above the grid after a decision (the popup is closed by then). */
  notice = signal<string | null>(null);

  private day = (value: string | null | undefined) => this.date.transform(value ?? null, 'mediumDate') ?? '';

  readonly columns: GridColumn[] = [
    { key: 'student_name', label: 'Student', filterable: true, value: (r: ApprovalItem) => r.student_name || `Student #${r.entity_id}` },
    { key: 'student_code', label: 'Student ID', filterable: true },
    { key: 'program_name', label: 'Program', filterable: true },
    { key: 'batch_name', label: 'Batch', filterable: true },
    { key: 'submitted_at', label: 'Submitted', value: (r: ApprovalItem) => this.day(r.submitted_at) },
    { key: 'status', label: 'Status', filterable: true, value: (r: ApprovalItem) => this.statusLabel(r.status) },
    { key: 'reviewed_at', label: 'Reviewed', value: (r: ApprovalItem) => this.day(r.reviewed_at) },
    {
      key: 'remarks',
      label: 'Remarks',
      filterable: true,
      value: (r: ApprovalItem) => (r.status === 'approved' ? (r.remarks || 'Completed') : (r.remarks || '—')),
    },
    { key: 'actions', label: 'Actions', sortable: false, width: '110px' },
  ];

  get rows(): ApprovalItem[] {
    if (this.tab === 'pending') return this.pending;
    if (this.tab === 'history') return this.reviewed;
    // All: still-pending first, then the reviewed ones (most recently reviewed first, as the server sends them).
    return [...this.pending, ...this.reviewed];
  }

  get softwareSkills() {
    return (this.detail?.skills ?? []).filter((s) => s.kind === 'software');
  }

  get softSkills() {
    return (this.detail?.skills ?? []).filter((s) => s.kind === 'soft');
  }

  initials(name: string | null): string {
    return (name ?? '?').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('');
  }

  links(p: StudentFullDetail['profile']): { label: string; url: string | null }[] {
    return [
      { label: 'LinkedIn', url: p.linkedin_url }, { label: 'Portfolio', url: p.portfolio_url },
      { label: 'GitHub', url: p.github_url }, { label: 'Behance', url: p.behance_url },
      { label: 'ArtStation', url: p.artstation_url }, { label: 'YouTube', url: p.youtube_url },
    ];
  }

  /** "2024-05" / "2024-05-01" -> "May 2024"; anything unparseable is shown as is. */
  month(value: string | null | undefined): string {
    if (!value) return '—';
    return istMonthLabel(value);
  }

  place(city?: string | null, state?: string | null): string {
    return [city, state].filter((x) => !!x).join(', ') || '—';
  }

  statusLabel(status: string): string {
    if (status === 'changes_requested') return 'Resubmit Required';
    return status.replace(/_/g, ' ');
  }

  selected: ApprovalItem | null = null;
  detail: StudentFullDetail | null = null;
  history: ApprovalHistoryEntry[] = [];
  comments = '';
  sendEmailOnApprove = true;
  deciding = signal(false);
  sendingEmail = signal(false);
  message = signal<string | null>(null);

  /** The ATS resume open in the shared CV popup (the same view the student gets). */
  cvResume: GeneratedResume | null = null;

  constructor(
    private approvalsService: ApprovalsService,
    private facultyService: FacultyService,
    private resumeService: ResumeService,
    private date: DatePipe,
  ) {}

  ngOnInit(): void {
    this.facultyService.getDashboard().subscribe((d) => (this.dashboard = d));
    this.load();
  }

  /** Each tab asks the API for its own list. All combines the pending and reviewed endpoints. */
  load(): void {
    this.loadTab(this.tab);
  }

  private loadSeq = 0;

  private loadTab(tab: Tab): void {
    const seq = ++this.loadSeq;
    this.loading.set(true);
    if (tab === 'pending') {
      this.approvalsService.listPending().subscribe({
        next: (items) => {
          if (seq !== this.loadSeq) return;
          this.pending = items;
          this.loading.set(false);
        },
        error: () => {
          if (seq !== this.loadSeq) return;
          this.loading.set(false);
        },
      });
      return;
    }
    if (tab === 'history') {
      this.approvalsService.listReviewed().subscribe({
        next: (items) => {
          if (seq !== this.loadSeq) return;
          this.reviewed = items;
          this.loading.set(false);
        },
        error: () => {
          if (seq !== this.loadSeq) return;
          this.loading.set(false);
        },
      });
      return;
    }
    forkJoin({
      pending: this.approvalsService.listPending(),
      reviewed: this.approvalsService.listReviewed(),
    }).subscribe({
      next: ({ pending, reviewed }) => {
        if (seq !== this.loadSeq) return;
        this.pending = pending;
        this.reviewed = reviewed;
        this.loading.set(false);
      },
      error: () => {
        if (seq !== this.loadSeq) return;
        this.loading.set(false);
      },
    });
  }

  /** True for a submission still waiting for a decision (it gets the approve / revise / reject actions). */
  isPending(item: ApprovalItem | null): boolean {
    return !!item && (item.status === 'submitted' || item.status === 'under_review');
  }

  get exportFile(): string {
    return this.tab === 'pending' ? 'resume-review-pending' : this.tab === 'history' ? 'resume-review-reviewed' : 'resume-review-all';
  }

  get emptyMessage(): string {
    if (this.tab === 'pending') return 'Nothing pending — scoped to your assigned batches.';
    if (this.tab === 'history') return 'No reviewed submissions yet.';
    return 'No submissions yet for your assigned batches.';
  }

  switchTab(tab: Tab): void {
    this.tab = tab;
    this.notice.set(null);
    this.closeReview();
    this.loadTab(tab);
  }

  closeReview(): void {
    this.selected = null;
    this.detail = null;
    this.closePdfPreview();
  }

  select(item: ApprovalItem): void {
    this.selected = item;
    this.detail = null;
    this.history = [];
    this.comments = '';
    this.sendEmailOnApprove = true;
    this.message.set(null);
    this.notice.set(null);
    this.approvalsService.getStudentFullDetail(item.entity_id).subscribe((d) => (this.detail = d));
    this.approvalsService.getHistory(item.id).subscribe((h) => (this.history = h));
  }

  decide(decision: 'approved' | 'changes_requested' | 'rejected'): void {
    if (!this.selected) return;
    if ((decision === 'changes_requested' || decision === 'rejected') && !this.comments.trim()) {
      this.message.set(`Comments are required to ${decision === 'rejected' ? 'reject' : 'request changes'}.`);
      return;
    }
    this.deciding.set(true);
    this.approvalsService.decide(this.selected.id, decision, this.comments || undefined, this.sendEmailOnApprove).subscribe({
      next: (res) => {
        this.deciding.set(false);
        const studentLabel = this.selected?.student_name ?? 'Student';
        if (decision === 'approved') {
          if (res?.email_sent) {
            this.notice.set(`${studentLabel}: Approved — resume PDF auto-generated & emailed to ${res.recipient_email || 'student'}.`);
          } else if (res?.email_sent === false) {
            this.notice.set(`${studentLabel}: Approved — profile verified. (Note: Email delivery failed: ${res.email_error || 'check mail settings'})`);
          } else {
            this.notice.set(`${studentLabel}: Approved — the student has been notified.`);
          }
        } else if (decision === 'changes_requested') {
          if (res?.email_sent) {
            this.notice.set(`${studentLabel}: Revision requested — resubmit instructions emailed to ${res.recipient_email || 'student'}.`);
          } else {
            this.notice.set(`${studentLabel}: Changes requested — the student has been notified.`);
          }
        } else {
          if (res?.email_sent) {
            this.notice.set(`${studentLabel}: Rejected — resubmit instructions emailed to ${res.recipient_email || 'student'}.`);
          } else {
            this.notice.set(`${studentLabel}: Rejected — the student has been notified.`);
          }
        }
        this.message.set(null);
        this.closeReview();
        this.load();
        this.facultyService.getDashboard().subscribe((d) => (this.dashboard = d));
      },
      error: (err) => {
        this.deciding.set(false);
        this.message.set(err?.error?.detail?.message ?? 'Could not record decision.');
      },
    });
  }

  resendResumeEmail(): void {
    if (!this.selected) return;
    this.sendingEmail.set(true);
    this.message.set(null);
    this.approvalsService.sendResumeEmail(this.selected.id).subscribe({
      next: (res) => {
        this.sendingEmail.set(false);
        if (res.success) {
          this.notice.set(res.message);
          this.message.set(`✓ ${res.message}`);
        } else {
          this.message.set(res.message || 'Could not send email.');
        }
      },
      error: (err) => {
        this.sendingEmail.set(false);
        this.message.set(err?.error?.detail?.message ?? err?.error?.detail ?? 'Failed to send resume email.');
      },
    });
  }

  /** Websites are already public (/media), so they open directly in a new tab; an ATS PDF opens in the
   * shared CV popup — the designed resume with a PDF download, as the student sees it. */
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

  closePdfPreview(): void {
    this.cvResume = null;
  }
}
