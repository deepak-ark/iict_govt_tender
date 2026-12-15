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

/** Software & Knowledge Level: an editable list of skills with a level each,
 * plus one-click suggestions from the student's programme. Saved together. */
@Component({
  selector: 'app-software-skills',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, WizardNavComponent, WizardBannerComponent],
  templateUrl: './software-skills.component.html',
})
export class SoftwareSkillsComponent implements OnInit {
  readonly levels: { value: SkillEntry['proficiency']; label: string }[] = [
    { value: 'beginner', label: 'Beginner' },
    { value: 'intermediate', label: 'Intermediate' },
    { value: 'advanced', label: 'Advanced' },
    { value: 'expert', label: 'Expert' },
  ];

  /** Programme skills worth suggesting as software knowledge (not soft skills or domain topics). */
  private readonly suggestibleCategories = ['software', 'technical', 'creative'];

  rows: SoftwareSkillRow[] = [];
  programSkills: Skill[] = [];
  locked = false;
  saving = false;
  saved = false;
  error = signal<string | null>(null);

  constructor(
    private studentService: StudentService,
    private programsService: ProgramsService,
    private router: Router,
  ) {}

  ngOnInit(): void {
    forkJoin([this.studentService.getMyProfile(), this.studentService.listSkills()]).subscribe(([profile, skills]) => {
      this.locked = profile.approval_status === 'approved';
      this.rows = skills
        .filter((s) => s.kind === 'software')
        .map((s) => ({ id: s.id, skill_id: s.skill_id, name: s.name ?? s.custom_name ?? '', proficiency: s.proficiency }));
      if (!this.rows.length) this.rows.push(this.blankRow());

      if (profile.program_id) {
        this.programsService.getProgram(profile.program_id).subscribe((program) => {
          this.programSkills = (program.skills ?? []).filter((s) =>
            this.suggestibleCategories.includes(String(s.category).toLowerCase()));
        });
      }
    });
  }

  /** The programme's skills the student hasn't listed yet. */
  get suggestions(): Skill[] {
    const taken = new Set(this.rows.map((r) => r.name.trim().toLowerCase()));
    return this.programSkills.filter((s) => !taken.has(s.name.toLowerCase()));
  }

  trackByIndex(index: number): number {
    return index;
  }

  addSuggestion(skill: Skill): void {
    // Reuse the blank starter row instead of leaving an empty line above the pick.
    const blank = this.rows.findIndex((r) => !r.name.trim() && !r.id);
    const row: SoftwareSkillRow = { skill_id: skill.id, name: skill.name, proficiency: 'intermediate' };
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
    this.studentService.saveSoftwareSkills(this.rows.filter((r) => r.name.trim())).subscribe({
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
      this.router.navigate(['/wizard/projects']);
      return;
    }
    this.persist(() => this.router.navigate(['/wizard/projects']));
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
