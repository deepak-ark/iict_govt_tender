import { Component, OnInit, signal } from '@angular/core';
import { runAutosave } from '../../../core/services/wizard-autosave.service';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { StudentService } from '../../../core/services/student.service';
import { ProgramsService } from '../../../core/services/programs.service';
import { Skill, SkillEntry, SoftwareSkillRow } from '../../../core/models/domain.models';

/** Offered when the student's programme hasn't set its own suggestions. */
const DEFAULT_SUGGESTIONS = [
  'Problem Solving', 'Client Communication', 'Storytelling', 'Creative Thinking', 'Project Management',
  'Time Management', 'Leadership', 'Presentation', 'Design Thinking', 'Out-spoken'
];

/** Professional & Soft Skills: click a suggestion (from the student's programme)
 * to add it, or type your own, then set a level for each. Saved together. */
@Component({
  selector: 'app-soft-skills',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './soft-skills.component.html',
})
export class SoftSkillsComponent implements OnInit {
  readonly levels: { value: SkillEntry['proficiency']; label: string }[] = [
    { value: 'beginner', label: 'Beginner' },
    { value: 'intermediate', label: 'Intermediate' },
    { value: 'advanced', label: 'Advanced' },
    { value: 'expert', label: 'Expert' },
  ];

  rows: SoftwareSkillRow[] = [];
  /** { id, name } — id is the master skill id when the programme supplied it. */
  private suggestionPool: { id: number | null; name: string }[] = DEFAULT_SUGGESTIONS.map((name) => ({ id: null, name }));
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  constructor(
    private studentService: StudentService,
    private programsService: ProgramsService,
    private router: Router,
  ) { }

  ngOnInit(): void {
    forkJoin([this.studentService.getMyProfile(), this.studentService.listSkills()]).subscribe(([profile, skills]) => {
      this.locked = profile.approval_status === 'approved';
      this.rows = skills
        .filter((s) => s.kind === 'soft')
        .map((s) => ({ id: s.id, skill_id: s.skill_id, name: s.name ?? s.custom_name ?? '', proficiency: s.proficiency }));
      if (!this.rows.length) this.rows.push(this.blankRow());

      if (profile.program_id) {
        this.programsService.getProgram(profile.program_id).subscribe((program) => {
          const own = (program.skills ?? []).filter((s: Skill) => String(s.category).toLowerCase() === 'soft_skill');
          if (own.length) this.suggestionPool = own.map((s) => ({ id: s.id, name: s.name }));
        });
      }
    });
  }

  /** Suggestions the student hasn't added yet. */
  get suggestions(): { id: number | null; name: string }[] {
    const taken = new Set(this.rows.map((r) => r.name.trim().toLowerCase()));
    return this.suggestionPool.filter((s) => !taken.has(s.name.toLowerCase()));
  }

  trackByIndex(index: number): number {
    return index;
  }

  addSuggestion(suggestion: { id: number | null; name: string }): void {
    // Reuse the blank starter row instead of leaving an empty line above the pick.
    const blank = this.rows.findIndex((r) => !r.name.trim() && !r.id);
    const row: SoftwareSkillRow = { skill_id: suggestion.id, name: suggestion.name, proficiency: 'intermediate' };
    if (blank >= 0) this.rows[blank] = row;
    else this.rows.push(row);
    this.saved = false;
  }

  add(): void {
    this.rows.push(this.blankRow());
    this.saved = false;
  }

  remove(index: number): void {
    this.rows.splice(index, 1);
    if (!this.rows.length) this.rows.push(this.blankRow());
    this.saved = false;
  }

  private persist(onDone: () => void): void {
    this.saving = true;
    this.saved = false;
    this.error.set(null);
    this.studentService.saveSoftSkills(this.rows.filter((r) => r.name.trim())).subscribe({
      next: (saved) => {
        this.saving = false;
        this.saved = true;
        this.rows = saved.map((s) => ({ id: s.id, skill_id: s.skill_id, name: s.name ?? '', proficiency: s.proficiency }));
        if (!this.rows.length) this.rows.push(this.blankRow());
        onDone();
      },
      error: (err) => {
        this.saving = false;
        this.error.set(err?.error?.detail?.message ?? 'Could not save your skills.');
      },
    });
  }

  save(): void {
    this.persist(() => undefined);
  }

  next(): void {
    if (this.locked) {
      this.router.navigate(['/wizard/declaration']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/declaration']));
  }

  private blankRow(): SoftwareSkillRow {
    return { skill_id: null, name: '', proficiency: 'intermediate' };
  }

  /** Moving to another tab saves whatever was changed here first (see autosaveGuard). */
  autosaveOnLeave(): Promise<boolean> {
    if (this.locked) return Promise.resolve(true);
    this.error.set(null);
    return runAutosave({ start: (done) => this.persist(done), busy: () => this.saving, failed: () => !!this.error() });
  }
}
