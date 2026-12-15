import { Component, ElementRef, OnInit, ViewChild, effect, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { forkJoin, of } from 'rxjs';
import { catchError, map } from 'rxjs/operators';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { ExperienceEntry } from '../../../core/models/domain.models';

/** One experience card: the saved entry plus a supporting document chosen but not yet uploaded. */
interface ExperienceCard extends ExperienceEntry {
  pendingFile: File | null;
}

/** Internship / work experience as editable cards, saved together; supporting documents upload after the save. */
@Component({
  selector: 'app-experience',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './experience.component.html',
})
export class ExperienceComponent implements OnInit {
  readonly employmentTypes = [
    { value: 'internship', label: 'Internship' },
    { value: 'full_time', label: 'Full-time' },
    { value: 'part_time', label: 'Part-time' },
    { value: 'contract', label: 'Contract' },
    { value: 'freelance', label: 'Freelance' },
    { value: 'apprenticeship', label: 'Apprenticeship' },
    { value: 'volunteer', label: 'Volunteer' },
  ];
  /** A soft guide so the entry fits the one-page CV; the hard limit (shown in the counter) is descriptionMax. */
  readonly descriptionGuide = 240;
  readonly descriptionMax = 1000;

  cards: ExperienceCard[] = [];
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  /** The error message sits under the page heading, far from the Next button, so bring it into view. */
  @ViewChild('errorBox') private errorBox?: ElementRef<HTMLElement>;

  constructor(private studentService: StudentService, private router: Router) {
    effect(() => {
      if (this.error()) {
        setTimeout(() => this.errorBox?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'center' }));
      }
    });
  }

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => (this.locked = p.approval_status === 'approved'));
    this.studentService.listExperience().subscribe((rows) => (this.cards = this.toCards(rows)));
  }

  /** The type dropdown's choices, plus the card's own value when it isn't one of them (e.g. from an uploaded CV). */
  typesFor(card: ExperienceEntry): { value: string; label: string }[] {
    const known = this.employmentTypes.some((t) => t.value === card.employment_type);
    return card.employment_type && !known
      ? [{ value: card.employment_type, label: card.employment_type.replace(/_/g, ' ') }, ...this.employmentTypes]
      : this.employmentTypes;
  }

  trackByIndex(index: number): number {
    return index;
  }

  heading(index: number): string {
    return `Experience ${index + 1}`;
  }

  descriptionLength(card: ExperienceEntry): number {
    return card.description?.length ?? 0;
  }

  onCurrentChange(card: ExperienceEntry): void {
    if (card.is_current) card.end_month = null;
  }

  onProofSelected(event: Event, card: ExperienceCard): void {
    const input = event.target as HTMLInputElement;
    card.pendingFile = input.files?.length ? input.files[0] : null;
    this.saved = false;
  }

  /** Documents come from an authenticated endpoint, so fetch the blob and open it in a new tab. */
  viewProof(event: Event, card: ExperienceCard): void {
    event.preventDefault();
    if (!card.id) return;
    this.studentService.getExperienceProof(card.id).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        window.open(url, '_blank');
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      },
      error: () => this.error.set('Could not open the supporting document.'),
    });
  }

  add(): void {
    this.cards.push(this.blankCard());
    this.saved = false;
  }

  remove(index: number): void {
    this.cards.splice(index, 1);
    if (!this.cards.length) this.cards.push(this.blankCard());
    this.saved = false;
  }

  /** Organisation, Position / Role, Type, Start, End (unless current) and Responsibilities are required. */
  private missingFields(c: ExperienceCard): string[] {
    const required: [string, string | null | undefined][] = [
      ['Organisation', c.organization],
      ['Position / Role', c.title],
      ['Type', c.employment_type],
      ['Start date', c.start_month],
      ['End date', c.is_current ? 'current' : c.end_month],
      ['Responsibilities', c.description],
    ];
    return required.filter(([, v]) => !v?.trim()).map(([label]) => label);
  }

  private persist(onDone: () => void): void {
    const filled = this.cards.filter((c) => this.hasAnyValue(c));
    for (const card of filled) {
      const missing = this.missingFields(card);
      if (missing.length) {
        this.error.set(`Fill in ${missing.join(', ')} for "${this.heading(this.cards.indexOf(card))}".`);
        return;
      }
      if (this.descriptionLength(card) > this.descriptionMax) {
        this.error.set(`Shorten the responsibilities for "${this.heading(this.cards.indexOf(card))}" to ${this.descriptionMax} characters or fewer.`);
        return;
      }
    }
    const backwards = filled.find((c) => !c.is_current && c.start_month && c.end_month && c.end_month < c.start_month);
    if (backwards) {
      this.error.set(`The end date is before the start date for "${this.heading(this.cards.indexOf(backwards))}".`);
      return;
    }
    this.saving = true;
    this.saved = false;
    this.error.set(null);
    this.studentService
      .saveExperience(filled.map(({ pendingFile, proof_asset_id, proof_filename, ...entry }) => entry))
      .subscribe({
        next: (rows) => {
          // Rows come back in card order (sort_order), so rows[i] is filled[i].
          const uploads = filled
            .map((card, i) => ({ card, id: rows[i]?.id }))
            .filter((u) => u.id && u.card.pendingFile);

          if (!uploads.length) return this.finish(rows, [], onDone);
          forkJoin(uploads.map((u) =>
            this.studentService.uploadExperienceProof(u.id!, u.card.pendingFile!).pipe(
              map(() => null),
              catchError((err) => of(`${u.card.organization}: ${err?.error?.detail?.message ?? 'could not upload the document.'}`)),
            ),
          )).subscribe((problems) => {
            this.studentService.listExperience().subscribe((fresh) =>
              this.finish(fresh, problems.filter((p): p is string => !!p), onDone));
          });
        },
        error: (err) => {
          this.saving = false;
          this.error.set(err?.error?.detail?.message ?? 'Could not save your experience.');
        },
      });
  }

  private finish(rows: ExperienceEntry[], problems: string[], onDone: () => void): void {
    this.saving = false;
    this.cards = this.toCards(rows);
    if (problems.length) {
      this.error.set(`Saved, but a supporting document was not uploaded — ${problems.join('; ')}`);
      return;
    }
    this.saved = true;
    onDone();
  }

  save(): void {
    this.persist(() => undefined);
  }

  next(): void {
    if (this.locked) {
      this.router.navigate(['/wizard/certifications']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/certifications']));
  }

  private toCards(rows: ExperienceEntry[]): ExperienceCard[] {
    return rows.length
      ? rows.map((r) => ({ ...r, is_current: !!r.is_current, pendingFile: null }))
      : [this.blankCard()];
  }

  private hasAnyValue(c: ExperienceCard): boolean {
    return [c.organization, c.title, c.employment_type, c.start_month, c.end_month, c.description]
      .some((v) => !!v?.toString().trim()) || !!c.is_current || !!c.pendingFile;
  }

  private blankCard(): ExperienceCard {
    return {
      title: '', organization: '', employment_type: null, start_month: null, end_month: null,
      is_current: false, description: null, pendingFile: null,
    };
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.persist(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
