import { Component, ElementRef, OnInit, ViewChild, effect, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { Program, StudentProfile } from '../../../core/models/domain.models';

type LinkKey = 'github_url' | 'youtube_url' | 'artstation_url' | 'behance_url';

/** Contact details and professional profile links. */
@Component({
  selector: 'app-contact-links',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './contact-links.component.html',
  styleUrl: './contact-links.component.scss',
})
export class ContactLinksComponent implements OnInit {
  profile: StudentProfile | null = null;
  program: Program | null = null;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  /** The error message sits under the page heading, far from the Next button, so bring it into view. */
  @ViewChild('errorBox') private errorBox?: ElementRef<HTMLElement>;

  /** Empty values are filled from the selected programme; the student can edit them. */
  readonly linkFields: { type: string; key: LinkKey; label: string; placeholder: string }[] = [
    { type: 'github', key: 'github_url', label: 'GitHub Profile', placeholder: 'https://github.com/…' },
    { type: 'youtube', key: 'youtube_url', label: 'YouTube Showreel', placeholder: 'https://youtube.com/…' },
    { type: 'artstation', key: 'artstation_url', label: 'ArtStation Profile', placeholder: 'https://artstation.com/…' },
    { type: 'behance', key: 'behance_url', label: 'Behance Profile', placeholder: 'https://behance.net/…' },
  ];

  constructor(
    private studentService: StudentService,
    private programsService: ProgramsService,
    private router: Router,
  ) {
    effect(() => {
      if (this.error()) {
        setTimeout(() => this.errorBox?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'center' }));
      }
    });
  }

  ngOnInit(): void {
    this.loadProfile();
  }

  private loadProfile(): void {
    this.studentService.getMyProfile().subscribe((p) => {
      this.profile = p;
      if (p.program_id) {
        this.programsService.getProgram(p.program_id).subscribe((prog) => {
          this.program = prog;
          this.prefillFromProgram();
        });
      }
    });
  }

  /** Fills any link the student hasn't entered with the programme's value —
   * shown immediately, persisted when they hit Save. Never overwrites
   * something they typed themselves. */
  private prefillFromProgram(): void {
    if (!this.profile || !this.program) return;
    for (const { key } of this.linkFields) {
      if (!this.profile[key] && this.program[key]) this.profile[key] = this.program[key]!;
    }
  }

  isRequired(linkType: string): boolean {
    return this.program?.required_links.some((l) => l.link_type === linkType && l.is_required) ?? false;
  }

  get locked(): boolean {
    return this.profile?.approval_status === 'approved';
  }

  /** Saves contact details and professional links. */
  private persist() {
    const {
      phone, professional_email, linkedin_url, portfolio_url,
      github_url, youtube_url, artstation_url, behance_url,
    } = this.profile!;
    return this.studentService.updateMyProfile({
      phone, professional_email, linkedin_url, portfolio_url,
      github_url, youtube_url, artstation_url, behance_url,
    });
  }

  save(onSaved?: () => void): void {
    if (!this.profile) return;
    this.saving = true;
    this.saved = false;
    this.error.set(null);
    this.persist().subscribe({
      next: () => {
        this.saving = false;
        this.saved = true;
        onSaved?.();
      },
      error: (err) => {
        this.saving = false;
        this.error.set(err?.error?.detail?.message ?? 'Could not save your details.');
      },
    });
  }

  /** Next saves everything on screen first, so nothing is lost if Save was never clicked.
   * An approved profile is locked (the server would refuse the save), so it just moves on. */
  next(): void {
    const go = () => this.router.navigate(['/wizard/career-summary']);
    if (this.locked) return void go();
    const missing = this.missingRequiredLinks();
    if (missing.length) {
      this.error.set(`Fill in ${missing.join(', ')} — required for your programme.`);
      return;
    }
    this.save(go);
  }

  /** Labels of the links the programme marks mandatory that are still empty. */
  private missingRequiredLinks(): string[] {
    if (!this.profile) return [];
    return this.linkFields
      .filter(({ type, key }) => this.isRequired(type) && !this.profile![key]?.trim())
      .map(({ label }) => label);
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (!this.profile || this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.save(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
