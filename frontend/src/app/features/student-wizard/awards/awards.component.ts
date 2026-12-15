import { Component, OnInit, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { forkJoin, of } from 'rxjs';
import { catchError, map } from 'rxjs/operators';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { AwardEntry } from '../../../core/models/domain.models';

/** One award card: the saved entry with a month-style date (the month picker
 * wants YYYY-MM) and any proof file chosen but not yet uploaded. */
interface AwardCard {
  id?: number;
  title: string;
  issuer: string | null;
  award_month: string | null;
  description: string | null;
  proof_asset_id?: number | null;
  proof_filename?: string | null;
  pendingFile: File | null;
}

/** Awards & achievements as editable cards, saved together; proof files upload after the save. */
@Component({
  selector: 'app-awards',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './awards.component.html',
})
export class AwardsComponent implements OnInit {
  readonly descriptionMax = 400;

  cards: AwardCard[] = [];
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  constructor(private studentService: StudentService, private router: Router) {}

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => (this.locked = p.approval_status === 'approved'));
    this.studentService.listAwards().subscribe((rows) => (this.cards = this.toCards(rows)));
  }

  trackByIndex(index: number): number {
    return index;
  }

  heading(index: number): string {
    return `Award ${index + 1}`;
  }

  descriptionLength(card: AwardCard): number {
    return card.description?.length ?? 0;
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

  onProofSelected(event: Event, card: AwardCard): void {
    const input = event.target as HTMLInputElement;
    card.pendingFile = input.files?.length ? input.files[0] : null;
    this.saved = false;
  }

  viewProof(card: AwardCard): void {
    if (!card.id) return;
    this.studentService.getAwardProof(card.id).subscribe((blob) => {
      const url = URL.createObjectURL(blob);
      window.open(url, '_blank');
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    });
  }

  private persist(onDone: () => void): void {
    const filled = this.cards.filter((c) => this.hasAnyValue(c));
    const untitled = filled.find((c) => !c.title.trim());
    if (untitled) {
      this.error.set(`Add a title for "${this.heading(this.cards.indexOf(untitled))}".`);
      return;
    }

    this.saving = true;
    this.saved = false;
    this.error.set(null);
    const previousIds = new Set(filled.filter((c) => c.id).map((c) => c.id!));
    this.studentService
      .saveAwards(filled.map((c) => ({
        id: c.id,
        title: c.title.trim(),
        issuer: c.issuer,
        award_date: c.award_month ? `${c.award_month}-01` : null,
        description: c.description,
      })))
      .subscribe({
        next: (rows) => {
          // Rows come back oldest-first, so the brand-new ones line up with the new cards in order.
          const created = rows.filter((r) => !previousIds.has(r.id!));
          let nextCreated = 0;
          const uploads = filled
            .map((card) => ({ card, id: card.id ?? created[nextCreated++]?.id }))
            .filter((u) => u.id && u.card.pendingFile);

          if (!uploads.length) return this.finish(rows, [], onDone);
          forkJoin(uploads.map((u) =>
            this.studentService.uploadAwardProof(u.id!, u.card.pendingFile!).pipe(
              map(() => null),
              catchError((err) => of(`${u.card.title}: ${err?.error?.detail?.message ?? 'could not upload the proof file.'}`)),
            ),
          )).subscribe((problems) => {
            this.studentService.listAwards().subscribe((fresh) =>
              this.finish(fresh, problems.filter((p): p is string => !!p), onDone));
          });
        },
        error: (err) => {
          this.saving = false;
          this.error.set(err?.error?.detail?.message ?? 'Could not save your awards.');
        },
      });
  }

  private finish(rows: AwardEntry[], problems: string[], onDone: () => void): void {
    this.saving = false;
    this.cards = this.toCards(rows);
    if (problems.length) {
      this.error.set(`Saved, but a proof file was not uploaded — ${problems.join('; ')}`);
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
      this.router.navigate(['/wizard/soft-skills']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/soft-skills']));
  }

  private toCards(rows: AwardEntry[]): AwardCard[] {
    if (!rows.length) return [this.blankCard()];
    return rows.map((r) => ({
      id: r.id,
      title: r.title,
      issuer: r.issuer,
      award_month: r.award_date ? r.award_date.slice(0, 7) : null,
      description: r.description,
      proof_asset_id: r.proof_asset_id,
      proof_filename: r.proof_filename,
      pendingFile: null,
    }));
  }

  private hasAnyValue(c: AwardCard): boolean {
    return [c.title, c.issuer, c.award_month, c.description].some((v) => !!v?.toString().trim()) || !!c.pendingFile;
  }

  private blankCard(): AwardCard {
    return { title: '', issuer: null, award_month: null, description: null, pendingFile: null };
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.persist(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
