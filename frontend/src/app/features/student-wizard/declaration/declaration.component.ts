import { Component, HostListener, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { CvPreviewModalComponent } from '../../resume/cv-preview-modal/cv-preview-modal.component';
import { TemplateChooserModalComponent } from '../../resume/template-chooser-modal/template-chooser-modal.component';
import { StudentService } from '../../../core/services/student.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { ResumeService } from '../../../core/services/resume.service';
import {
  ChecklistItem, DeclarationLine, GeneratedResume, ResumeTemplate, StudentProfile, StudentRequestSummary, SubmissionChecklist,
} from '../../../core/models/domain.models';
import { istToday } from '../../../core/utils/ist';

@Component({
  selector: 'app-declaration',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent, CvPreviewModalComponent, TemplateChooserModalComponent],
  templateUrl: './declaration.component.html',
})
export class DeclarationComponent implements OnInit {
  lines: DeclarationLine[] = [];
  accepted: Record<number, boolean> = {};
  checklist: SubmissionChecklist | null = null;
  requestSummary: StudentRequestSummary | null = null;
  studentName = '';
  studentCode = '';
  programmeName = '';
  locked = false;
  today = istToday();
  submitting = signal(false);
  submitError = signal<string | null>(null);
  submitted = signal(false);

  // ---- "Before you generate" checklist popup ----
  checklistOpen = signal(false);
  templates: ResumeTemplate[] = [];
  selectedTemplate = '';
  generating = signal(false);
  generateError = signal<string | null>(null);
  justGenerated = signal(false);
  /** The latest ATS resume, and whether its preview popup is open. */
  latestPdf = signal<GeneratedResume | null>(null);
  previewOpen = signal(false);
  /** "Generate ATS Resume" opens the template chooser popup first. */
  chooserOpen = signal(false);
  /** The portfolio website: generated in one click, no template step. */
  generatingSite = signal(false);
  latestSite = signal<GeneratedResume | null>(null);
  siteGenerated = signal(false);

  constructor(
    private studentService: StudentService,
    private programsService: ProgramsService,
    private resumeService: ResumeService,
  ) {}

  isChangesRequested = false;
  lastFacultyRemarks: string | null = null;

  ngOnInit(): void {
    this.refreshChecklist();
    this.studentService.getMyProfile().subscribe((profile: StudentProfile) => {
      this.studentName = [profile.first_name, profile.last_name].filter(Boolean).join(' ');
      this.studentCode = profile.student_code;
      this.locked = profile.approval_status === 'approved';
      this.isChangesRequested = profile.approval_status === 'changes_requested';
      this.programsService.listDeclarations().subscribe((lines) => (this.lines = lines));
      if (profile.program_id) {
        this.programsService.getProgram(profile.program_id).subscribe((p) => (this.programmeName = p.name));
      }
    });
    this.studentService.listDeclarationAcceptances().subscribe((rows) => {
      const next = { ...this.accepted };
      for (const row of rows) {
        if (!(row.declaration_line_id in this.accepted)) {
          next[row.declaration_line_id] = row.accepted;
        }
      }
      this.accepted = next;
    });
    this.studentService.getMyRequests().subscribe((r) => {
      this.requestSummary = r;
      if (r.requests?.length && (r.requests[0].status === 'rejected' || r.requests[0].status === 'changes_requested')) {
        this.lastFacultyRemarks = r.requests[0].comments;
      }
    });
    this.resumeService.listTemplates().subscribe((t) => {
      this.templates = t;
      if (t.length) this.selectedTemplate = t[0].code;
    });
  }

  refreshChecklist(): void {
    this.studentService.getChecklist().subscribe((c) => (this.checklist = c));
  }

  /** Amber for anything worth a look (not done, or done with a catch); green only when fully fine. */
  isWarning(item: ChecklistItem): boolean {
    return !item.satisfied || !!item.notice;
  }

  /** Required items that are still missing — these stop a submission. */
  get blockingCount(): number {
    return this.checklist?.items.filter((i) => i.blocking !== false && !i.satisfied).length ?? 0;
  }

  /** Attempts used / left come from the server; `blocked` once the last attempt was declined. */
  get blocked(): boolean {
    return !!this.requestSummary?.blocked;
  }

  get awaitingReview(): boolean {
    return (this.requestSummary?.pending_requests ?? 0) > 0;
  }

  get attemptSlots(): number[] {
    return Array.from({ length: this.requestSummary?.max_submissions ?? 2 }, (_, i) => i + 1);
  }

  get pdfGenerated(): boolean {
    return !!this.checklist?.items.find((i) => i.code === 'resume_pdf')?.satisfied;
  }

  /** Resume generation is disabled only when locked (approved), awaiting review, or blocked. */
  get atsAlreadyGenerated(): boolean {
    return this.locked || this.awaitingReview || this.blocked;
  }

  openChecklist(): void {
    this.generateError.set(null);
    this.justGenerated.set(false);
    this.refreshChecklist();
    this.siteGenerated.set(false);
    this.chooserOpen.set(false);
    this.resumeService.listGenerated().subscribe((rows) => {
      this.latestPdf.set(rows.find((r) => r.kind === 'pdf') ?? null);
      this.latestSite.set(rows.find((r) => r.kind === 'website') ?? null);
    });
    this.checklistOpen.set(true);
  }

  /** Esc (or the overlay / Go back) closes the resume preview first, then the checklist. */
  @HostListener('document:keydown.escape')
  closeChecklist(): void {
    if (this.previewOpen()) this.previewOpen.set(false);
    else if (this.chooserOpen()) { if (!this.generating()) this.chooserOpen.set(false); }
    else if (!this.generating() && !this.generatingSite()) this.checklistOpen.set(false);
  }

  templateName(code: string | undefined): string {
    return this.templates.find((t) => t.code === code)?.name ?? code ?? '';
  }

  /** "Generate ATS Resume": pick the design first. Only the first resume can be generated. */
  openChooser(): void {
    if (this.generating() || this.atsAlreadyGenerated) return;
    this.generateError.set(null);
    this.chooserOpen.set(true);
  }

  /** "Generate Portfolio Website": builds the student's single-page site straight away. */
  generateSite(): void {
    if (this.generatingSite() || this.generating()) return;
    this.generatingSite.set(true);
    this.generateError.set(null);
    this.siteGenerated.set(false);
    this.resumeService.generateWebsite(this.selectedTemplate || this.templates[0]?.code || 'classic-ats').subscribe({
      next: (site) => {
        this.generatingSite.set(false);
        this.latestSite.set(site);
        this.siteGenerated.set(true);
        this.refreshChecklist();
      },
      error: (err) => {
        this.generatingSite.set(false);
        this.generateError.set(err?.error?.detail?.message ?? 'Could not generate the portfolio website.');
      },
    });
  }

  siteUrl(site: GeneratedResume): string {
    return site.public_url ? this.resumeService.publicWebsiteUrl(site.public_url) : '';
  }

  generateAts(): void {
    if (!this.selectedTemplate || this.generating() || this.atsAlreadyGenerated) return;
    this.generating.set(true);
    this.generateError.set(null);
    this.justGenerated.set(false);
    this.resumeService.generatePdf(this.selectedTemplate).subscribe({
      next: (resume) => {
        this.generating.set(false);
        this.chooserOpen.set(false);
        this.justGenerated.set(true);
        this.latestPdf.set(resume);
        this.previewOpen.set(true); // show the generated resume straight away
        this.refreshChecklist();
      },
      error: (err) => {
        this.generating.set(false);
        this.generateError.set(err?.error?.detail?.message ?? 'Could not generate the ATS resume.');
      },
    });
  }

  toggle(line: DeclarationLine): void {
    const next = !this.accepted[line.id];
    this.accepted[line.id] = next;
    this.studentService.acceptDeclaration(line.id, next).subscribe(() => this.refreshChecklist());
  }

  submit(): void {
    this.submitting.set(true);
    this.submitError.set(null);
    this.studentService.submit().subscribe({
      next: () => {
        this.submitting.set(false);
        this.submitted.set(true);
        this.studentService.getMyRequests().subscribe((r) => (this.requestSummary = r));
      },
      error: (err) => {
        this.submitting.set(false);
        this.submitError.set(err?.error?.detail?.message ?? 'Could not submit — open the checklist to see what is left.');
      },
    });
  }
}
