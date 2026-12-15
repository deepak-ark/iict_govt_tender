import { Component, HostListener, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { CvPreviewModalComponent } from '../cv-preview-modal/cv-preview-modal.component';
import { TemplateChooserModalComponent } from '../template-chooser-modal/template-chooser-modal.component';
import { ResumeService } from '../../../core/services/resume.service';
import { StudentService } from '../../../core/services/student.service';
import { GeneratedResume, ResumeTemplate, StudentProfile } from '../../../core/models/domain.models';

type Target = 'pdf' | 'website';

/** Generate Resume: "Generate ATS Resume" opens a "Choose your CV template" popup; confirming generates the
 * resume in that design and shows it in the CV preview popup. The portfolio website uses the same chooser
 * (the template sets its colour theme). */
@Component({
  selector: 'app-resume-preview',
  standalone: true,
  imports: [CommonModule, RouterLink, CvPreviewModalComponent, TemplateChooserModalComponent],
  templateUrl: './resume-preview.component.html',
  styleUrl: './resume-preview.component.scss',
})
export class ResumePreviewComponent implements OnInit {
  profile: StudentProfile | null = null;
  templates: ResumeTemplate[] = [];
  generated: GeneratedResume[] = [];

  selectedTemplate: string | null = null;
  /** Which deliverable the template chooser popup is open for (null = closed). */
  choosing: Target | null = null;
  /** The ATS resume currently shown in the preview popup. */
  previewResume: GeneratedResume | null = null;

  generatingPdf = signal(false);
  generatingWebsite = signal(false);
  /** The last error came from generating the website (shown under its own button). */
  websiteError = false;
  error = signal<string | null>(null);
  portfolioAutoFilled = signal(false);

  constructor(
    private resumeService: ResumeService,
    private studentService: StudentService,
  ) {}

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => (this.profile = p));
    this.resumeService.listTemplates().subscribe((t) => {
      this.templates = t;
      if (t.length) this.selectedTemplate = t[0].code;
    });
    this.loadGenerated();
  }

  get canGenerate(): boolean {
    // Resume generation happens BEFORE submission (submitting requires a
    // generated resume on the checklist) — so this only needs a name on
    // file, not a submitted/approved profile.
    return !!this.profile && !!this.profile.first_name && !!this.profile.last_name;
  }

  get busy(): boolean {
    return this.generatingPdf() || this.generatingWebsite();
  }

  loadGenerated(): void {
    this.resumeService.listGenerated().subscribe((g) => (this.generated = g));
  }

  /** Backed by the DB-loaded `generated` list (not a transient signal set
   * only right after clicking Generate), so the link survives a page
   * refresh — `generated` is sorted newest-first by the backend. */
  get latestWebsite(): GeneratedResume | null {
    return this.generated.find((g) => g.kind === 'website') ?? null;
  }

  get pdfCount(): number {
    return this.generated.filter((g) => g.kind === 'pdf').length;
  }

  // ---- template chooser popup
  openChooser(target: Target): void {
    if (target === 'pdf' && this.pdfCount > 0) return;
    this.error.set(null);
    this.websiteError = false;
    this.choosing = target;
  }

  @HostListener('document:keydown.escape')
  closePopups(): void {
    if (this.busy) return;
    this.choosing = null;
    this.previewResume = null;
  }

  /** "Generate" inside the chooser: builds the chosen deliverable in the chosen template. */
  confirmChoice(): void {
    if (!this.selectedTemplate || !this.choosing) return;
    if (this.choosing === 'pdf') this.generatePdf();
  }

  generatePdf(): void {
    if (!this.selectedTemplate || this.pdfCount > 0) return;
    this.error.set(null);
    this.generatingPdf.set(true);
    this.resumeService.generatePdf(this.selectedTemplate).subscribe({
      next: (res) => {
        this.generatingPdf.set(false);
        this.choosing = null;
        this.previewResume = res;
        this.loadGenerated();
      },
      error: (err) => {
        this.generatingPdf.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not generate the PDF resume.');
      },
    });
  }

  viewPastPdf(row: GeneratedResume): void {
    this.error.set(null);
    this.previewResume = row;
  }

  /** Display name of a template code, e.g. "Professional ATS". */
  templateName(code: string | undefined): string {
    return this.templates.find((t) => t.code === code)?.name ?? code ?? '';
  }

  /** The portfolio website is built straight from the student's profile - no chooser and no sample page. */
  generateWebsite(): void {
    const theme = this.selectedTemplate || this.templates[0]?.code;
    if (!theme || this.busy) return;
    this.error.set(null);
    this.websiteError = false;
    this.generatingWebsite.set(true);
    this.portfolioAutoFilled.set(false);
    const hadPortfolioUrl = !!this.profile?.portfolio_url;
    this.resumeService.generateWebsite(theme).subscribe({
      next: () => {
        this.generatingWebsite.set(false);
        this.choosing = null;
        this.loadGenerated();
        // The backend auto-fills an empty Portfolio Website with this new
        // site (see generate_website_resume) — reload the profile so the
        // rest of the app (and the Contact & Links step) sees it, and flag
        // it here so the student knows it happened without hunting for it.
        this.studentService.getMyProfile().subscribe((p) => {
          this.profile = p;
          if (!hadPortfolioUrl && p.portfolio_url) this.portfolioAutoFilled.set(true);
        });
      },
      error: (err) => {
        this.generatingWebsite.set(false);
        this.websiteError = true;
        this.error.set(err?.error?.detail?.message ?? 'Could not generate the resume website.');
      },
    });
  }

  publicUrl(row: GeneratedResume): string {
    return row.public_url ? this.resumeService.publicWebsiteUrl(row.public_url) : '';
  }

  downloadWebsiteHtml(row: GeneratedResume): void {
    this.resumeService.downloadGenerated(row.id).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${row.template_code}-resume.html`;
        a.click();
        URL.revokeObjectURL(url);
      },
      error: (err) => {
        this.error.set(err?.error?.detail?.message ?? 'Could not download the resume website.');
      },
    });
  }
}
