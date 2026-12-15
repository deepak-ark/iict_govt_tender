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
import { CertificationEntry } from '../../../core/models/domain.models';

/** One certification card: the saved entry with month-style dates (the
 * month pickers want YYYY-MM) and any proof file chosen but not yet uploaded. */
interface CertCard {
  id?: number;
  name: string;
  issuing_organization: string | null;
  credential_id: string | null;
  credential_url: string | null;
  issue_month: string | null;
  expiry_month: string | null;
  proof_asset_id?: number | null;
  proof_filename?: string | null;
  pendingFile: File | null;
}

/** Certifications as editable cards, saved together; proof files upload after the save. */
@Component({
  selector: 'app-certifications',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './certifications.component.html',
})
export class CertificationsComponent implements OnInit {
  cards: CertCard[] = [];
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  constructor(private studentService: StudentService, private router: Router) {}

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => (this.locked = p.approval_status === 'approved'));
    this.loadCards();
  }

  private loadCards(): void {
    this.studentService.listCertifications().subscribe((rows) => (this.cards = this.toCards(rows)));
  }

  trackByIndex(index: number): number {
    return index;
  }

  heading(index: number): string {
    return `Certification ${index + 1}`;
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

  onProofSelected(event: Event, card: CertCard): void {
    const input = event.target as HTMLInputElement;
    card.pendingFile = input.files?.length ? input.files[0] : null;
    this.saved = false;
  }

  viewProof(card: CertCard): void {
    if (!card.id) return;
    this.studentService.getCertificationProof(card.id).subscribe((blob) => {
      const url = URL.createObjectURL(blob);
      window.open(url, '_blank');
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    });
  }

  private persist(onDone: () => void): void {
    const filled = this.cards.filter((c) => this.hasAnyValue(c));
    const unnamed = filled.find((c) => !c.name.trim());
    if (unnamed) {
      this.error.set(`Add the certification name for "${this.heading(this.cards.indexOf(unnamed))}".`);
      return;
    }
    const backwards = filled.find((c) => c.issue_month && c.expiry_month && c.expiry_month < c.issue_month);
    if (backwards) {
      this.error.set(`The expiry date is before the issue date for "${this.heading(this.cards.indexOf(backwards))}".`);
      return;
    }

    this.saving = true;
    this.saved = false;
    this.error.set(null);
    const previousIds = new Set(filled.filter((c) => c.id).map((c) => c.id!));
    this.studentService
      .saveCertifications(filled.map((c) => ({
        id: c.id,
        name: c.name.trim(),
        issuing_organization: c.issuing_organization,
        credential_id: c.credential_id,
        credential_url: c.credential_url,
        issue_date: c.issue_month ? `${c.issue_month}-01` : null,
        expiry_date: c.expiry_month ? `${c.expiry_month}-01` : null,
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
            this.studentService.uploadCertificationProof(u.id!, u.card.pendingFile!).pipe(
              map(() => null),
              catchError((err) => of(`${u.card.name}: ${err?.error?.detail?.message ?? 'could not upload the proof file.'}`)),
            ),
          )).subscribe((problems) => {
            this.studentService.listCertifications().subscribe((fresh) =>
              this.finish(fresh, problems.filter((p): p is string => !!p), onDone));
          });
        },
        error: (err) => {
          this.saving = false;
          this.error.set(err?.error?.detail?.message ?? 'Could not save your certifications.');
        },
      });
  }

  private finish(rows: CertificationEntry[], problems: string[], onDone: () => void): void {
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
      this.router.navigate(['/wizard/awards']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/awards']));
  }

  private toCards(rows: CertificationEntry[]): CertCard[] {
    if (!rows.length) return [this.blankCard()];
    return rows.map((r) => ({
      id: r.id,
      name: r.name,
      issuing_organization: r.issuing_organization,
      credential_id: r.credential_id,
      credential_url: r.credential_url,
      issue_month: r.issue_date ? r.issue_date.slice(0, 7) : null,
      expiry_month: r.expiry_date ? r.expiry_date.slice(0, 7) : null,
      proof_asset_id: r.proof_asset_id,
      proof_filename: r.proof_filename,
      pendingFile: null,
    }));
  }

  private hasAnyValue(c: CertCard): boolean {
    return [c.name, c.issuing_organization, c.credential_id, c.credential_url, c.issue_month, c.expiry_month]
      .some((v) => !!v?.toString().trim()) || !!c.pendingFile;
  }

  private blankCard(): CertCard {
    return {
      name: '', issuing_organization: null, credential_id: null, credential_url: null,
      issue_month: null, expiry_month: null, pendingFile: null,
    };
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.persist(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
