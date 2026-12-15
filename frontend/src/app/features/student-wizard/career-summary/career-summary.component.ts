import { CommonModule } from '@angular/common';
import { Component, HostListener, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { PlacementPreference, StudentProfile } from '../../../core/models/domain.models';
import { StudentService } from '../../../core/services/student.service';

@Component({
  selector: 'app-career-summary',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './career-summary.component.html',
  styleUrl: './career-summary.component.scss',
})
export class CareerSummaryComponent implements OnInit {
  profile: StudentProfile | null = null;
  pref: PlacementPreference = {
    target_job_roles: [],
    preferred_locations: null,
    work_mode: null,
    employment_type: null,
    expected_salary: null,
    willing_to_relocate: false,
    notice_period: null,
    open_to_internship: true,
    open_to_full_time: true,
  };
  picked: string[] = [];
  readonly maxPicks = 3;
  readonly maxChars = 600;
  saving = false;
  generating = false;
  saved = false;
  error = signal<string | null>(null);
  generationError = signal<string | null>(null);

  // ---- sample summaries written around the picked job targets
  samples: { style: string; text: string }[] = [];
  sampleTargets: string[] = [];
  samplesAi = true;
  loadingSamples = false;
  samplesOpen = false;
  samplesError = signal<string | null>(null);

  constructor(private studentService: StudentService, private router: Router) {}

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((profile) => (this.profile = profile));
    this.studentService.getPlacementPreference().subscribe((pref) => {
      this.pref = pref;
      this.picked = [pref.role_priority_1, pref.role_priority_2, pref.role_priority_3]
        .filter((role): role is string => !!role);
    });
  }

  get locked(): boolean {
    return this.profile?.approval_status === 'approved';
  }

  priorityOf(role: string): number {
    return this.picked.indexOf(role) + 1;
  }

  toggleRole(role: string): void {
    if (this.locked) return;
    const index = this.picked.indexOf(role);
    if (index >= 0) this.picked.splice(index, 1);
    else if (this.picked.length < this.maxPicks) this.picked.push(role);
    this.saved = false;
  }

  /** Opens the popup; the samples are written the first time, and again only on "Write new samples". */
  openSamples(): void {
    if (!this.picked.length) return;
    this.samplesOpen = true;
    // Samples are tied to the targets they were written for: a different pick means new samples.
    if (!this.samples.length || this.sampleTargets.join('|') !== this.picked.join('|')) this.showSamples();
  }

  closeSamples(): void {
    this.samplesOpen = false;
  }

  onSamplesBackdrop(e: MouseEvent): void {
    if (e.target === e.currentTarget) this.closeSamples();
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.samplesOpen) this.closeSamples();
  }

  /** The AI shows 2-3 sample summaries for the job targets picked above, as a guide to what a good summary looks like. */
  showSamples(): void {
    if (!this.profile || this.loadingSamples || !this.picked.length) return;
    this.loadingSamples = true;
    this.samplesError.set(null);
    this.studentService.summarySamples(this.picked).subscribe({
      next: (r) => {
        this.samples = r.samples;
        this.sampleTargets = r.targets;
        this.samplesAi = r.ai;
        this.loadingSamples = false;
      },
      error: (err) => {
        this.loadingSamples = false;
        this.samplesError.set(err?.error?.detail?.message ?? 'Could not load sample summaries. Please try again.');
      },
    });
  }

  useSample(text: string): void {
    if (!this.profile || this.locked) return;
    this.profile.professional_summary = text.slice(0, this.maxChars);
    this.saved = false;
  }

  generateSummary(): void {
    if (!this.profile || this.locked || this.generating) return;
    this.generating = true;
    this.generationError.set(null);
    this.studentService.generateProfessionalSummary(this.picked).subscribe({
      next: ({ summary }) => {
        this.profile!.professional_summary = summary;
        this.generating = false;
        this.saved = false;
      },
      error: (err) => {
        this.generating = false;
        this.generationError.set(
          err?.error?.detail?.message ?? err?.error?.detail ?? 'Could not generate a professional summary. Please try again.',
        );
      },
    });
  }

  private persist() {
    return forkJoin([
      this.studentService.updateMyProfile({ professional_summary: this.profile!.professional_summary }),
      this.studentService.setPlacementPreference({
        ...this.pref,
        role_priority_1: this.picked[0] ?? null,
        role_priority_2: this.picked[1] ?? null,
        role_priority_3: this.picked[2] ?? null,
      }),
    ]);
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
        this.error.set(err?.error?.detail?.message ?? 'Could not save your target roles and professional summary.');
      },
    });
  }

  next(): void {
    const go = () => this.router.navigate(['/wizard/education']);
    if (this.locked) go();
    else this.save(go);
  }

  autosaveOnLeave(): Promise<boolean> {
    // AI generation and manual edits remain local drafts. This page persists
    // them only through next(), when the student explicitly presses Next.
    return Promise.resolve(true);
  }
}
