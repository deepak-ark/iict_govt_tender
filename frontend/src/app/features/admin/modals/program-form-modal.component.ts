import { Component, EventEmitter, Input, OnInit, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Observable, concat, defer, forkJoin, last, of, switchMap } from 'rxjs';
import { ProgramsService } from '../../../core/services/programs.service';
import { OpportunityCategory, Program, ProgramCreatePayload, ProgramRequiredLink } from '../../../core/models/domain.models';

type LinkType = 'github' | 'youtube' | 'artstation' | 'behance';
type LinkKey = 'github_url' | 'youtube_url' | 'artstation_url' | 'behance_url';

/** The one category every programme's career roles live under. */
const JOB_TARGETS = 'Job Targets';

/** A career role being edited in the popup. `id` / `categoryId` are set for ones already saved. */
interface RoleDraft {
  id?: number;
  categoryId?: number;
  text: string;
}

/** Add / Edit Program popup: the essentials plus the programme's Career Opportunities - one "Job Targets"
 * list of roles (what students pick their target roles from). Objectives, features, cover image and soft
 * skills are filled in from the programme's Details page. */
@Component({
  selector: 'app-program-form-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  styles: [`
    .career-block { margin-top: 16px; padding: 14px 16px; border: 1px solid #e5e7eb; border-left: 4px solid #6d28d9; border-radius: 8px; background: #fcfcfe; }
    .career-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 10px; flex-wrap: wrap; }
    .career-head h3 { margin: 0; font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #6d28d9; }
    .career-roles { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }
    .career-role { display: inline-flex; align-items: center; gap: 6px; padding: 2px 4px 2px 10px; border-radius: 14px; background: #f1ebfd; color: #4b1fa8; font-size: 12.5px; font-weight: 600; }
    .career-role button { border: 0; background: none; color: #6d28d9; font-size: 15px; line-height: 1; cursor: pointer; padding: 0 4px; }
    .career-role button:hover { color: #c71944; }
    .career-add { display: flex; gap: 8px; }
    .career-add input { flex: 1; }
    .link-label-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 0.4rem; }
    .mandatory-check { display: inline-flex; align-items: center; gap: 6px; margin: 0; font-size: 12.5px; font-weight: 600; color: #6d28d9; cursor: pointer; user-select: none; }
    .mandatory-check input { width: 15px; height: 15px; margin: 0; accent-color: #6d28d9; cursor: pointer; }
  `],
  template: `
    <div class="app-modal" (click)="close()" role="dialog" aria-modal="true" aria-labelledby="programFormTitle">
      <div class="app-modal-panel" (click)="$event.stopPropagation()">
        <header class="app-modal-head">
          <div>
            <h2 id="programFormTitle">{{ program ? 'Edit Program' : 'Add Program' }}</h2>
          <!--  <p *ngIf="!program">Add the basics and the career opportunities now &mdash; open Details afterwards for objectives, features and more.</p>
            <p *ngIf="program">Update the basics and career opportunities. Objectives, features and the cover image are on the Details page.</p> -->
          </div>
          <button type="button" class="app-modal-close" (click)="close()" aria-label="Close">&times;</button>
        </header>

        <div class="app-modal-body">
          <div class="modal-grid">
            <label class="field span-2">
              <span class="form-label">Program Name <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.name" name="name" placeholder="e.g. Bachelor of Computer Applications" />
            </label>
            <label class="field">
              <span class="form-label">Program Code <span class="required">*</span></span>
              <input class="form-control" type="text" [(ngModel)]="draft.code" name="code" placeholder="e.g. UG-GAME-DEV" [disabled]="!!program" [title]="program ? 'The code cannot be changed once a program exists' : ''" />
            </label>
            <label class="field">
              <span class="form-label">Duration</span>
              <input class="form-control" type="text" [(ngModel)]="draft.duration_label" name="duration" placeholder="e.g. 24 Months" />
            </label>
            <label class="field span-2">
              <span class="form-label">Tagline</span>
              <input class="form-control" type="text" [(ngModel)]="draft.tagline" name="tagline" placeholder="e.g. From Imagination to Interactive Reality" />
            </label>
            <label class="field span-2" *ngIf="program">
              <span class="form-label">Full description</span>
              <textarea class="form-control" rows="4" [(ngModel)]="draft.description" name="description"></textarea>
            </label>
            <label class="field span-2">
              <span class="form-label">Short description</span>
              <textarea class="form-control" rows="4" maxlength="300" [(ngModel)]="draft.short_description" name="shortDescription"></textarea>
            </label>
            <div class="field" *ngFor="let l of linkFields">
              <div class="link-label-row">
                <label class="form-label mb-0" [for]="'link-' + l.type">{{ l.label }}</label>
                <label class="mandatory-check" [title]="'Students of this programme must fill in their ' + l.label">
                  <input type="checkbox" [(ngModel)]="mandatory[l.type]" [name]="'mandatory-' + l.type" />
                  Is mandatory
                </label>
              </div>
              <input class="form-control" type="url" [id]="'link-' + l.type" [(ngModel)]="draft[l.key]" [name]="l.type" [placeholder]="l.placeholder" />
            </div>
          </div>
          <!-- Career Opportunities: one "Job Targets" list; only roles are added or removed -->
          <section class="career-block">
            <div class="career-head">
              <h3>Career Opportunities &mdash; Job Targets</h3>
              <span class="muted small">Students choose their target job roles from these.</span>
            </div>
            <div class="career-roles">
              <span class="career-role" *ngFor="let r of roles; let ri = index">{{ r.text }}
                <button type="button" (click)="removeRole(ri)" [attr.aria-label]="'Remove ' + r.text">&times;</button>
              </span>
              <span class="muted small" *ngIf="!roles.length">No roles yet &mdash; add the roles students can target.</span>
            </div>
            <div class="career-add">
              <input class="form-control" type="text" [(ngModel)]="newRole" name="newRole" placeholder="Add a role, e.g. 3D Artist" (keydown.enter)="addRole(); $event.preventDefault()" />
              <button type="button" class="btn" (click)="addRole()" [disabled]="!newRole.trim()">Add role</button>
            </div>
          </section>

          <!-- <p class="muted small mt-2 mb-0">The links pre-fill a student's Contact &amp; Professional Links step when they select this programme.</p> -->
          <p class="error-text mt-2 mb-0" *ngIf="error()">{{ error() }}</p>
        </div>

        <footer class="app-modal-foot">
          <button type="button" class="btn" (click)="close()" [disabled]="saving()">Cancel</button>
          <button type="button" class="btn-common" (click)="save()" [disabled]="saving() || !draft.name.trim() || !draft.code.trim()">
            {{ saving() ? (program ? 'Saving…' : 'Creating…') : (program ? 'Save changes' : 'Create program') }}
          </button>
        </footer>
      </div>
    </div>
  `,
})
export class ProgramFormModalComponent implements OnInit {
  /** Set to edit an existing program instead of creating one. */
  @Input() program: Program | null = null;
  @Output() created = new EventEmitter<Program>();
  @Output() updated = new EventEmitter<Program>();
  @Output() closed = new EventEmitter<void>();

  draft: ProgramCreatePayload = {
    name: '', code: '', duration_label: '', tagline: '', short_description: '',
    github_url: '', youtube_url: '', artstation_url: '', behance_url: '',
  };
  saving = signal(false);
  error = signal<string | null>(null);

  /** The four programme links; each can be made mandatory on the student's Contact & Professional Links step. */
  readonly linkFields: { type: LinkType; key: LinkKey; label: string; placeholder: string }[] = [
    { type: 'github', key: 'github_url', label: 'GitHub Profile', placeholder: 'https://github.com/…' },
    { type: 'youtube', key: 'youtube_url', label: 'YouTube Showreel', placeholder: 'https://youtube.com/…' },
    { type: 'artstation', key: 'artstation_url', label: 'ArtStation Profile', placeholder: 'https://artstation.com/…' },
    { type: 'behance', key: 'behance_url', label: 'Behance Profile', placeholder: 'https://behance.net/…' },
  ];
  mandatory: Record<LinkType, boolean> = { github: false, youtube: false, artstation: false, behance: false };

  roles: RoleDraft[] = [];
  newRole = '';
  /** The categories as loaded for an existing program, to work out what was removed and where new roles go. */
  private original: OpportunityCategory[] = [];

  constructor(private programsService: ProgramsService) { }

  ngOnInit(): void {
    const p = this.program;
    if (!p) return;
    this.programsService.listOpportunityCategories(p.id).subscribe((cats) => {
      this.original = cats;
      // Every saved role, whichever category it sits in, shown as one list.
      this.roles = cats.flatMap((c) => c.roles.map((r) => ({ id: r.id, categoryId: c.id, text: r.text })));
    });
    this.draft = {
      name: p.name, code: p.code, duration_label: p.duration_label ?? '', tagline: p.tagline ?? '',
      short_description: p.short_description ?? '', description: p.description ?? '',
      github_url: p.github_url ?? '', youtube_url: p.youtube_url ?? '',
      artstation_url: p.artstation_url ?? '', behance_url: p.behance_url ?? '',
    };
    for (const l of this.linkFields) {
      this.mandatory[l.type] = (p.required_links ?? []).some((r) => r.link_type === l.type && r.is_required);
    }
  }

  /** The "Is mandatory" ticks, sent with every create / edit. */
  private requiredLinks(): ProgramRequiredLink[] {
    return this.linkFields.map((l) => ({ link_type: l.type, is_required: this.mandatory[l.type] }));
  }

  close(): void {
    if (!this.saving()) this.closed.emit();
  }

  // ---- career opportunities (one "Job Targets" list; only roles are added or removed)
  addRole(): void {
    const text = this.newRole.trim();
    if (!text) return;
    if (this.roles.some((r) => r.text.toLowerCase() === text.toLowerCase())) {
      this.error.set(`"${text}" is already in the list.`);
      return;
    }
    this.error.set(null);
    this.roles.push({ text });
    this.newRole = '';
  }

  removeRole(index: number): void {
    this.roles.splice(index, 1);
  }

  /** Saves the roles against the programme: removes what was taken out, adds what is new under "Job Targets". */
  private syncOpportunities(programId: number): Observable<unknown> {
    if (this.newRole.trim()) this.addRole(); // a role typed but not yet added still counts

    const ops: Observable<unknown>[] = [];
    const kept = new Set(this.roles.filter((r) => r.id).map((r) => r.id));
    for (const cat of this.original) {
      for (const role of cat.roles) {
        if (!kept.has(role.id)) ops.push(defer(() => this.programsService.removeOpportunityRole(cat.id, role.id)));
      }
    }

    const fresh = this.roles.filter((r) => !r.id);
    if (fresh.length) {
      const existing = this.original.find((c) => c.name.trim().toLowerCase() === JOB_TARGETS.toLowerCase());
      const category$: Observable<{ id: number }> = existing
        ? of(existing)
        : defer(() => this.programsService.addOpportunityCategory(programId, JOB_TARGETS));
      ops.push(category$.pipe(switchMap((cat) => forkJoin(fresh.map((r) => this.programsService.addOpportunityRole(cat.id, r.text))))));
    }
    return ops.length ? concat(...ops).pipe(last()) : of(null);
  }

  save(): void {
    if (this.program) return this.saveEdit();
    this.saving.set(true);
    this.error.set(null);
    this.programsService.createProgram({ ...this.draft, required_links: this.requiredLinks() }).subscribe({
      next: (program) => {
        this.syncOpportunities(program.id).subscribe({
          next: () => { this.saving.set(false); this.created.emit(program); },
          error: () => {
            // The program exists; only some career roles failed. They can finish them from its Details page.
            this.saving.set(false);
            this.created.emit(program);
          },
        });
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not create the program. Check the program code is unique.');
      },
    });
  }

  private saveEdit(): void {
    const { code, ...changes } = this.draft; // the code is fixed once a program exists
    this.saving.set(true);
    this.error.set(null);
    this.programsService.updateProgram(this.program!.id, { ...changes, required_links: this.requiredLinks() }).subscribe({
      next: (program) => {
        this.syncOpportunities(program.id).subscribe({
          next: () => {
            // Hand back the programme with its fresh career opportunities so the list behind shows them.
            this.programsService.listOpportunityCategories(program.id).subscribe((cats) => {
              this.saving.set(false);
              this.updated.emit({ ...program, opportunity_categories: cats });
            });
          },
          error: () => {
            this.saving.set(false);
            this.error.set('Program saved, but some career opportunities could not be updated. Try again.');
          },
        });
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not save the program.');
      },
    });
  }
}
