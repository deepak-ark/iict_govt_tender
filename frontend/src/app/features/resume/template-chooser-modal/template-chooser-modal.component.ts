import { Component, EventEmitter, Input, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { ResumeService } from '../../../core/services/resume.service';
import { ResumeTemplate } from '../../../core/models/domain.models';

/** "Choose your CV template" popup: the available resume designs as selectable cards with a live thumbnail of
 * each. Used wherever a resume is generated (Generate Resume page, the checklist before submitting). The parent
 * owns the generating itself - this only picks the design and says "go". */
@Component({
  selector: 'app-template-chooser-modal',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './template-chooser-modal.component.html',
  styleUrl: './template-chooser-modal.component.scss',
})
export class TemplateChooserModalComponent {
  @Input() templates: ResumeTemplate[] = [];
  @Input() selected: string | null = null;
  /** What is being generated: the ATS resume, or the portfolio website (the template sets its colour theme). */
  @Input() mode: 'pdf' | 'website' = 'pdf';
  @Input() busy = false;
  @Input() error: string | null = null;
  @Output() selectedChange = new EventEmitter<string>();
  @Output() confirm = new EventEmitter<void>();
  @Output() closed = new EventEmitter<void>();

  private sampleUrlCache = new Map<string, SafeResourceUrl>();

  constructor(private resumeService: ResumeService, private sanitizer: DomSanitizer) {}

  sampleUrl(templateCode: string): SafeResourceUrl {
    let url = this.sampleUrlCache.get(templateCode);
    if (!url) {
      url = this.sanitizer.bypassSecurityTrustResourceUrl(this.resumeService.sampleTemplateUrl(templateCode));
      this.sampleUrlCache.set(templateCode, url);
    }
    return url;
  }

  pick(code: string): void {
    this.selected = code;
    this.selectedChange.emit(code);
  }

  close(): void {
    if (!this.busy) this.closed.emit();
  }
}
