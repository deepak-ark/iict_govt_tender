import { Component, OnDestroy, OnInit, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, Program, StudentProfile } from '../../../core/models/domain.models';
import {
  COUNTRIES, DEFAULT_COUNTRY, citiesForState, countryLabel, statesForCountry,
} from '../../../core/data/location-master-data';
import { istYear } from '../../../core/utils/ist';

/** `list` plus `current` when it's set but missing from it (same array otherwise). */
function withCurrent(list: string[], current: string | null | undefined): string[] {
  return !current || list.includes(current) ? list : [current, ...list];
}

@Component({
  selector: 'app-personal-info',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './personal-info.component.html',
 styleUrl: './personal-info.component.scss',

})
export class PersonalInfoComponent implements OnInit, OnDestroy {
  profile: StudentProfile | null = null;
  programs: Program[] = [];
  batches: Batch[] = [];
  countries = COUNTRIES;
  countryLabel = countryLabel;

  // Batch Year narrows the Batch Number list; picking a batch sets the year
  // back, so the two always agree (both are views onto the single batch_id).
  batchYear: number | null = null;
  /** The year-of-passing choices depend on both, so a saved value is only checked once they've arrived. */
  private programsLoaded = false;
  private batchesLoaded = false;

  readonly months = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
  ];

  saving = signal(false);
  saved = signal(false);
  error = signal<string | null>(null);
  uploadingPhoto = signal(false);
  photoError = signal<string | null>(null);
  photoUrl: string | null = null;
  private photoObjectUrl: string | null = null;

  constructor(
    private studentService: StudentService,
    private programsService: ProgramsService,
    private academicService: AcademicService,
    private router: Router,
  ) {}

  ngOnInit(): void {
    this.loadProfile();
    this.programsService.listPrograms().subscribe((programs) => {
      this.programs = programs;
      this.programsLoaded = true;
      this.normalizePassingYear();
    });
  }

  private loadProfile(): void {
    this.studentService.getMyProfile().subscribe((p) => {
      // Country defaults to India for every new profile — it's the
      // institute's home country and the common case by a wide margin.
      if (!p.country) p.country = DEFAULT_COUNTRY;
      this.profile = p;
      if (p.program_id) this.loadBatches(p.program_id);
      else this.batchesLoaded = true;
      this.normalizePassingYear();
      if (p.profile_photo_asset_id) this.loadPhoto();
    });
  }

  ngOnDestroy(): void {
    this.revokePhoto();
  }

  private loadPhoto(): void {
    this.studentService.getProfilePhoto().subscribe({
      next: (blob) => this.showPhoto(blob),
      error: () => this.revokePhoto(),
    });
  }

  private showPhoto(blob: Blob): void {
    this.revokePhoto();
    this.photoObjectUrl = URL.createObjectURL(blob);
    this.photoUrl = this.photoObjectUrl;
  }

  private revokePhoto(): void {
    if (this.photoObjectUrl) URL.revokeObjectURL(this.photoObjectUrl);
    this.photoObjectUrl = null;
    this.photoUrl = null;
  }

  onPhotoSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file || !this.profile || this.profile.approval_status === 'approved') return;
    if (!/\.(jpe?g|png)$/i.test(file.name)) {
      this.photoError.set('Photo must be a JPG or PNG file.');
      return;
    }
    this.uploadingPhoto.set(true);
    this.photoError.set(null);
    this.studentService.uploadProfilePhoto(file).subscribe({
      next: (updated) => {
        if (this.profile) this.profile.profile_photo_asset_id = updated.profile_photo_asset_id;
        this.showPhoto(file);
        this.uploadingPhoto.set(false);
      },
      error: (err) => {
        this.uploadingPhoto.set(false);
        this.photoError.set(err?.error?.detail?.message ?? 'Could not upload your photo.');
      },
    });
  }

  private loadBatches(programId: number): void {
    // Every batch of the programme (not just active ones): the student's own batch is shown read-only.
    this.academicService.listBatches({ programId }).subscribe((batches) => {
      this.batches = batches;
      this.batchYear = batches.find((b) => b.id === this.profile?.batch_id)?.year ?? null;
      this.batchesLoaded = true;
      this.normalizePassingYear();
    });
  }

  onProgramChange(): void {
    if (!this.profile) return;
    this.profile.batch_id = null;
    this.batchYear = null;
    this.batches = [];
    if (this.profile.program_id) this.loadBatches(this.profile.program_id);
  }

  /** "UG Diploma in Interactive Video Game Design & Development (2 yrs)" */
  /** The programme and batch the institute enrolled this student in - shown, never edited. */
  get currentProgramLabel(): string {
    const p = this.programs.find((x) => x.id === this.profile?.program_id);
    return p ? this.programLabel(p) : '';
  }

  get currentBatch(): Batch | null {
    return this.batches.find((b) => b.id === this.profile?.batch_id) ?? null;
  }

  programLabel(p: Program): string {
    return p.duration_label ? `${p.name} (${p.duration_label})` : p.name;
  }

  get batchYears(): number[] {
    return [...new Set(this.batches.map((b) => b.year))].sort((a, b) => b - a);
  }

  get batchesForYear(): Batch[] {
    return this.batchYear ? this.batches.filter((b) => b.year === this.batchYear) : this.batches;
  }

  onBatchYearChange(): void {
    if (!this.profile) return;
    const current = this.batches.find((b) => b.id === this.profile!.batch_id);
    if (current && current.year !== this.batchYear) this.profile.batch_id = null;
  }

  onBatchChange(): void {
    this.batchYear = this.batches.find((b) => b.id === this.profile?.batch_id)?.year ?? this.batchYear;
  }

  /** Months in the programme, read from its duration label ("2 yrs" → 24,
   * "6 months" → 6, "48 Months" → 48); null when it can't be read.
   * Mirrors backend services/passing_years.py. */
  private programmeMonths(): number | null {
    const label = this.programs.find((x) => x.id === this.profile?.program_id)?.duration_label;
    const match = label?.match(/(\d+(?:\.\d+)?)\s*(y|yr|yrs|year|years|m|mo|mos|month|months)\b/i);
    if (!match) return null;
    const amount = parseFloat(match[1]);
    const months = match[2].toLowerCase().startsWith('y') ? amount * 12 : amount;
    return months > 0 ? months : null;
  }

  /** Batch year onwards, one year per (started) year of the programme:
   * batch 2026 + 2 yrs → 2026, 2027; batch 2026 + 6 months → 2026.
   * Null when there's no batch or the duration can't be read. */
  private get programmePassingYears(): number[] | null {
    const start = this.currentBatch?.year;
    const months = this.programmeMonths();
    if (!start || months === null) return null;
    const count = Math.max(1, Math.ceil(months / 12));
    return Array.from({ length: count }, (_, i) => start + i);
  }

  /** The student's batch year and the years their programme runs into. Without
   * a batch or a readable duration, falls back to a window of past years (never
   * later than this year) plus whatever's already saved. */
  get passingYears(): number[] {
    const fromProgramme = this.programmePassingYears;
    if (fromProgramme) return fromProgramme;
    const now = istYear();
    const years = new Set<number>();
    for (let y = now; y >= now - 30; y--) years.add(y);
    const saved = this.profile?.year_of_passing;
    if (saved && saved <= now) years.add(saved);
    return [...years].sort((a, b) => b - a);
  }

  /** A saved year that isn't one of the choices (e.g. picked before this rule)
   * is cleared so the student picks again. Runs once profile, programmes and
   * batches have all loaded. */
  private normalizePassingYear(): void {
    if (!this.profile || !this.programsLoaded || !this.batchesLoaded) return;
    const saved = this.profile.year_of_passing;
    if (saved && !this.passingYears.includes(saved)) this.profile.year_of_passing = null;
  }

  // A saved value that isn't in the master list (e.g. a smaller town read from
  // the resume) is kept as an extra option so the dropdown still shows it.
  get availableStates(): string[] {
    return withCurrent(statesForCountry(this.profile?.country ?? null), this.profile?.state);
  }

  get availableCities(): string[] {
    if (!this.profile?.state) return [];
    return withCurrent(citiesForState(this.profile.country ?? null, this.profile.state), this.profile.city);
  }

  /** Standardized master data drives the State/City dropdowns for India;
   * other countries fall back to free-text entry (see location-master-data.ts). */
  get stateIsDropdown(): boolean {
    return this.profile?.country === DEFAULT_COUNTRY;
  }

  onCountryChange(): void {
    if (!this.profile) return;
    this.profile.state = null;
    this.profile.city = null;
  }

  onStateChange(): void {
    if (!this.profile) return;
    this.profile.city = null;
  }

  save(onSaved?: () => void): void {
    if (!this.profile) return;
    const year = this.profile.year_of_passing;
    if (year && !this.passingYears.includes(year)) {
      this.error.set(this.programmePassingYears
        ? `Year of passing must be one of ${this.passingYears.join(', ')} for your batch and programme.`
        : `Year of passing cannot be later than the current year (${istYear()}).`);
      return;
    }
    this.saving.set(true);
    this.saved.set(false);
    this.error.set(null);
    const {
      first_name, last_name, gender, city, state, country,
      year_of_passing, passing_month,
    } = this.profile;
    this.studentService
      .updateMyProfile({
        first_name, last_name, gender, city, state, country,
        year_of_passing, passing_month,
      })
      .subscribe({
        next: () => {
          this.saving.set(false);
          this.saved.set(true);
          onSaved?.();
        },
        error: (err) => {
          this.saving.set(false);
          this.error.set(err?.error?.detail?.message ?? 'Could not save your details.');
        },
      });
  }

  /** Next saves everything on screen first, so nothing is lost if Save Draft was never clicked.
   * An approved profile is locked (the server would refuse the save), so it just moves on. */
  next(): void {
    const go = () => this.router.navigate(['/wizard/contact-links']);
    if (this.profile?.approval_status === 'approved') go();
    else this.save(go);
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (!this.profile || this.profile.approval_status === 'approved') return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.save(done), busy: () => this.saving(), failed: () => !!this.error() });
  }
}
