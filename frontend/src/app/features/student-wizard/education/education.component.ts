import { Component, OnInit, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { EducationEntry } from '../../../core/models/domain.models';
import { istYear } from '../../../core/utils/ist';

/** Education as editable cards, latest/highest qualification first — the first
 * card is what the CV and portfolio lead with. Everything is saved together. */
@Component({
  selector: 'app-education',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './education.component.html',
})
export class EducationComponent implements OnInit {
  readonly qualifications = [
    '10th / SSC', '12th / HSC', 'Diploma', "Bachelor's Degree", "Master's Degree",
    'Post Graduate Diploma', 'Doctorate / PhD', 'Certificate Course', 'Other',
  ];

  entries: EducationEntry[] = [];
  /** Completion can be any month up to the end of this year, never a later year. */
  readonly currentYear = istYear();
  readonly maxMonth = `${istYear()}-12`;
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  constructor(private studentService: StudentService, private router: Router) {}

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => (this.locked = p.approval_status === 'approved'));
    this.studentService.listEducation().subscribe((rows) => {
      this.entries = rows.length ? rows : [this.emptyEntry()];
    });
  }

  /** The dropdown's choices, plus the card's own value when it isn't one of
   * them (e.g. "B.Tech" filled in from an uploaded CV) so it's never lost. */
  optionsFor(entry: EducationEntry): string[] {
    return entry.qualification && !this.qualifications.includes(entry.qualification)
      ? [entry.qualification, ...this.qualifications]
      : this.qualifications;
  }

  trackByIndex(index: number): number {
    return index;
  }

  heading(index: number): string {
    return index === 0 ? 'Latest / Highest Qualification' : `Earlier Qualification ${index}`;
  }

  add(): void {
    this.entries.push(this.emptyEntry());
    this.saved = false;
  }

  remove(index: number): void {
    this.entries.splice(index, 1);
    if (!this.entries.length) this.entries.push(this.emptyEntry());
    this.saved = false;
  }

  /** Saves the cards, then runs onDone. Completely blank cards are skipped. */
  private persist(onDone: () => void): void {
    const filled = this.entries.filter((e) => this.hasAnyValue(e));
    const missing = filled.find((e) => !e.qualification?.trim());
    if (missing) {
      this.error.set(`Choose a qualification for "${this.heading(this.entries.indexOf(missing))}".`);
      return;
    }
    const future = filled.find((e) => e.completion_month && Number(e.completion_month.slice(0, 4)) > this.currentYear);
    if (future) {
      this.error.set(`Year of passing cannot be later than the current year (${this.currentYear}) - check "${this.heading(this.entries.indexOf(future))}".`);
      return;
    }
    this.saving = true;
    this.saved = false;
    this.error.set(null);
    this.studentService.saveEducation(filled).subscribe({
      next: (rows) => {
        this.saving = false;
        this.saved = true;
        this.entries = rows.length ? rows : [this.emptyEntry()];
        onDone();
      },
      error: (err) => {
        this.saving = false;
        this.error.set(err?.error?.detail?.message ?? 'Could not save your education.');
      },
    });
  }

  save(): void {
    this.persist(() => undefined);
  }

  next(): void {
    if (this.locked) {
      this.router.navigate(['/wizard/software-skills']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/software-skills']));
  }

  private hasAnyValue(e: EducationEntry): boolean {
    return [e.qualification, e.stream, e.institution, e.university_or_board, e.completion_month, e.grade]
      .some((v) => !!v?.toString().trim());
  }

  private emptyEntry(): EducationEntry {
    return { qualification: '', stream: null, institution: null, university_or_board: null, completion_month: null, grade: null };
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.persist(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
