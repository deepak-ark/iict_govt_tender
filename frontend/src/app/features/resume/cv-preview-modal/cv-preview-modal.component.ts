import { Component, ElementRef, EventEmitter, Input, OnChanges, OnDestroy, Output, SimpleChanges, ViewChild } from '@angular/core';
import { CommonModule, DatePipe } from '@angular/common';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { ResumeService } from '../../../core/services/resume.service';
import { GeneratedResume } from '../../../core/models/domain.models';

/** Popup that shows a generated ATS resume (PDF) exactly as it was built from the
 * chosen template, with a one-click PDF download. Used after "Generate ATS Resume"
 * on the checklist popup and on the Generate Resume page. */
@Component({
  selector: 'app-cv-preview-modal',
  standalone: true,
  imports: [CommonModule, DatePipe],
  templateUrl: './cv-preview-modal.component.html',
})
export class CvPreviewModalComponent implements OnChanges, OnDestroy {
  @Input() resume: GeneratedResume | null = null;
  @Input() templateName = '';
  @Input() studentName = '';
  @Input() studentCode = '';
  @Input() programme = '';
  @Output() closed = new EventEmitter<void>();

  safeUrl: SafeResourceUrl | null = null;
  loading = false;
  downloading = false;
  error: string | null = null;
  /** True when the preview frame has left the CV (a link was followed inside it). */
  navigatedAway = false;
  private blobUrl: string | null = null;
  @ViewChild('cvFrame') private frame?: ElementRef<HTMLIFrameElement>;

  constructor(private resumeService: ResumeService, private sanitizer: DomSanitizer) {}

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['resume']) this.load();
  }

  ngOnDestroy(): void {
    this.release();
  }

  close(): void {
    if (this.resume) this.closed.emit();
  }

  /** Shows the resume as the designed HTML page; if this PDF predates the HTML
   * snapshot, falls back to showing the PDF itself. */
  private load(): void {
    this.release();
    this.error = null;
    if (!this.resume) return;
    this.loading = true;
    const resume = this.resume;

    const showPdf = (): void => {
      this.fetchPdf(resume).subscribe({
        next: (blob) => this.show(blob),
        error: (err) => this.fail(err),
      });
    };

    if (!resume.preview_url) {
      showPdf();
      return;
    }
    this.resumeService.getPreviewHtml(resume.preview_url).subscribe({
      next: (html) => this.show(new Blob([this.linksInNewTab(html)], { type: 'text/html' })),
      error: () => showPdf(),
    });
  }

  /** The student's own route, or the reviewer-scoped one the server put in download_url. */
  private fetchPdf(resume: GeneratedResume) {
    return resume.download_url ? this.resumeService.downloadByUrl(resume.download_url) : this.resumeService.downloadGenerated(resume.id);
  }

  /** Links in the CV (LinkedIn, portfolio, project links…) open in a new tab, so
   * the preview itself never navigates away from the CV. */
  private linksInNewTab(html: string): string {
    const base = '<base target="_blank">';
    return /<head[^>]*>/i.test(html) ? html.replace(/<head[^>]*>/i, (head) => head + base) : base + html;
  }

  /** Fires on every page load inside the preview. If it's showing anything other
   * than the CV (e.g. a link that opened in the frame), offer a way back. */
  onFrameLoad(): void {
    const frame = this.frame?.nativeElement;
    if (!frame || !this.blobUrl) return;
    let href: string | null = null;
    try {
      href = frame.contentWindow?.location.href ?? null;
    } catch {
      href = null; // cross-origin page: we're definitely not on the CV
    }
    this.navigatedAway = href !== this.blobUrl && href !== 'about:blank';
  }

  /** Reloads the CV in the preview after a link took the frame elsewhere. */
  backToCv(): void {
    const frame = this.frame?.nativeElement;
    if (!frame || !this.blobUrl) return;
    this.navigatedAway = false;
    frame.src = this.blobUrl;
  }

  private show(blob: Blob): void {
    this.navigatedAway = false;
    this.blobUrl = URL.createObjectURL(blob);
    this.safeUrl = this.sanitizer.bypassSecurityTrustResourceUrl(this.blobUrl);
    this.loading = false;
  }

  private fail(err: any): void {
    this.loading = false;
    this.error = err?.error?.detail?.message ?? 'The resume was generated, but could not be loaded for preview.';
  }

  private release(): void {
    if (this.blobUrl) URL.revokeObjectURL(this.blobUrl);
    this.blobUrl = null;
    this.safeUrl = null;
  }

  /** The PDF is fetched on demand — it is the same design as the preview above. */
  download(): void {
    if (!this.resume || this.downloading) return;
    const resume = this.resume;
    this.downloading = true;
    this.fetchPdf(resume).subscribe({
      next: (blob) => {
        const base = (this.studentName || 'resume').trim().replace(/[^\w]+/g, '-').replace(/^-|-$/g, '');
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${base}-ATS-resume-${resume.template_code}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
        this.downloading = false;
      },
      error: (err) => {
        this.downloading = false;
        this.error = err?.error?.detail?.message ?? 'Could not download the PDF.';
      },
    });
  }
}
