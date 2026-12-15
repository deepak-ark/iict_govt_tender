import { Component, ElementRef, OnInit, ViewChild, effect, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { ProgramProject, ProjectCard, ProjectEntry } from '../../../core/models/domain.models';
/** Projects as editable cards, latest first. A title that matches one of the
 * programme's curriculum projects links to it; anything else is the student's own. */
@Component({
  selector: 'app-projects',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './projects.component.html',
})
export class ProjectsComponent implements OnInit {
  readonly projectTypes = [
    'Academic Project', 'Industry Project', 'Personal Project', 'Group Project',
    'Client Project', 'Competition Project', 'Internship Project', 'Freelance Project',
  ];
  /** Keeps a project to what fits the one-page CV; a soft guide, not a hard stop. */
  readonly descriptionGuide = 500;
  readonly descriptionMax = 500;

  cards: ProjectCard[] = [];
  curriculumProjects: ProgramProject[] = [];
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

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

  /** The error message sits under the page heading, far from the Next button, so bring it into view. */
  @ViewChild('errorBox') private errorBox?: ElementRef<HTMLElement>;

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((profile) => {
      this.locked = profile.approval_status === 'approved';
      if (profile.program_id) {
        this.programsService.listProgramProjects(profile.program_id).subscribe((p) => (this.curriculumProjects = p));
      }
      this.studentService.listProjects().subscribe((entries) => (this.cards = this.toCards(entries)));
    });
  }

  private toCards(entries: ProjectEntry[]): ProjectCard[] {
    if (!entries.length) return [this.blankCard()];
    return entries.map((e) => ({
      id: e.id,
      program_project_id: e.program_project_id,
      title: e.title ?? e.title_override ?? '',
      project_type: e.project_type ?? null,
      role: e.role ?? null,
      tools: e.tools,
      description: e.description,
      project_url: e.project_url,
    }));
  }

  trackByIndex(index: number): number {
    return index;
  }

  heading(index: number): string {
    return `Project ${index + 1}`;
  }

  /** Typing a curriculum project's exact title links the card to it. */
  onTitleChange(card: ProjectCard): void {
    const match = this.curriculumProjects.find((p) => p.title.toLowerCase() === card.title.trim().toLowerCase());
    card.program_project_id = match ? match.id : null;
  }

  descriptionLength(card: ProjectCard): number {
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

  private persist(onDone: () => void): void {
    const filled = this.cards.filter((c) => this.hasAnyValue(c));
    for (const card of filled) {
      const missing = this.missingFields(card);
      if (missing.length) {
        this.error.set(`Fill in ${missing.join(', ')} for "${this.heading(this.cards.indexOf(card))}".`);
        return;
      }
    }
    this.saving = true;
    this.saved = false;
    this.error.set(null);
    this.studentService.saveProjects(filled).subscribe({
      next: (rows) => {
        this.saving = false;
        this.saved = true;
        this.cards = this.toCards(rows);
        onDone();
      },
      error: (err) => {
        this.saving = false;
        this.error.set(err?.error?.detail?.message ?? 'Could not save your projects.');
      },
    });
  }

  save(): void {
    this.persist(() => undefined);
  }

  next(): void {
    if (this.locked) {
      this.router.navigate(['/wizard/experience']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/experience']));
  }

  /** Title, Type, Role, Tools Used and Description are required on every filled card. */
  private missingFields(c: ProjectCard): string[] {
    const required: [string, string | null | undefined][] = [
      ['Title', c.title],
      ['Type', c.project_type],
      ['Role', c.role],
      ['Tools Used', c.tools],
      ['Description', c.description],
    ];
    return required.filter(([, v]) => !v?.trim()).map(([label]) => label);
  }

  private hasAnyValue(c: ProjectCard): boolean {
    return [c.title, c.project_type, c.role, c.tools, c.description, c.project_url].some((v) => !!v?.trim());
  }

  private blankCard(): ProjectCard {
    return { program_project_id: null, title: '', project_type: null, role: null, tools: null, description: null, project_url: null };
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.persist(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
