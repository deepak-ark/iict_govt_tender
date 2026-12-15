import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Observable } from 'rxjs';
import { PointListEditorComponent } from '../point-list-editor/point-list-editor.component';
import { ProgramsService } from '../../../../core/services/programs.service';
import { OpportunityCategory, Program, ProgramCreatePayload } from '../../../../core/models/domain.models';
import { mediaUrl } from '../../../../core/utils/media-url';

type DetailTab = 'objectives' | 'features' | 'usps' | 'enrollment' | 'opportunities';

const TABS: { id: DetailTab; label: string }[] = [
  { id: 'objectives', label: 'Program Objectives' },
  { id: 'features', label: 'Key Course Features' },
  { id: 'usps', label: 'Why Choose Us? (USP)' },
  { id: 'enrollment', label: 'Enrollment Process' },
  { id: 'opportunities', label: 'Career Opportunities' },
];

@Component({
  selector: 'app-program-form',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, PointListEditorComponent],
  templateUrl: './program-form.component.html',
  styleUrl: './program-form.component.scss',
})
export class ProgramFormComponent implements OnInit {
  tabs = TABS;
  activeTab = signal<DetailTab>('objectives');

  isEditMode = false;
  program: Program | null = null;

  basic: ProgramCreatePayload = {
    name: '', code: '', duration_label: '', tagline: '', short_description: '', description: '',
    github_url: '', youtube_url: '', artstation_url: '', behance_url: '',
  };

  /** Soft skills offered as one-click suggestions on a student's Professional & Soft Skills step. */
  softSkills: string[] = [];
  newSoftSkill = '';

  saving = signal(false);
  saved = signal(false);
  error = signal<string | null>(null);

  newCategoryName = '';
  addingCategory = signal(false);
  detailBusy = signal(false);
  detailError = signal<string | null>(null);

  coverUploading = signal(false);
  coverError = signal<string | null>(null);
  readonly mediaUrl = mediaUrl;

  constructor(private programsService: ProgramsService, private route: ActivatedRoute, private router: Router) {}

  ngOnInit(): void {
    const idParam = this.route.snapshot.paramMap.get('id');
    if (idParam) {
      this.isEditMode = true;
      this.programsService.getProgram(Number(idParam)).subscribe((p) => this.loadInto(p));
    }
  }

  private loadInto(p: Program): void {
    this.program = p;
    this.basic = {
      name: p.name, code: p.code, duration_label: p.duration_label,
      tagline: p.tagline, short_description: p.short_description, description: p.description,
      github_url: p.github_url ?? '', youtube_url: p.youtube_url ?? '',
      artstation_url: p.artstation_url ?? '', behance_url: p.behance_url ?? '',
    };
    this.softSkills = (p.skills ?? [])
      .filter((s) => String(s.category).toLowerCase() === 'soft_skill')
      .map((s) => s.name);
  }

  /** Adds the typed skill(s); a comma separates several at once. */
  addSoftSkill(): void {
    for (const raw of this.newSoftSkill.split(',')) {
      const name = raw.trim();
      if (name && !this.softSkills.some((s) => s.toLowerCase() === name.toLowerCase())) this.softSkills.push(name);
    }
    this.newSoftSkill = '';
    this.saved.set(false);
  }

  removeSoftSkill(index: number): void {
    this.softSkills.splice(index, 1);
    this.saved.set(false);
  }

  saveBasic(): void {
    this.saving.set(true);
    this.saved.set(false);
    this.error.set(null);

    if (this.isEditMode && this.program) {
      const { code, ...updatable } = this.basic; // code is immutable after creation
      this.addSoftSkill(); // anything typed but not yet added
      this.programsService.updateProgram(this.program.id, { ...updatable, soft_skills: this.softSkills }).subscribe({
        next: (p) => { this.loadInto(p); this.saving.set(false); this.saved.set(true); },
        error: (err) => { this.saving.set(false); this.error.set(err?.error?.detail?.message ?? 'Could not save.'); },
      });
    } else {
      this.addSoftSkill();
      this.programsService.createProgram({ ...this.basic, soft_skills: this.softSkills }).subscribe({
        next: (p) => {
          this.saving.set(false);
          this.saved.set(true);
          // Now that the program exists, switch this same page into edit
          // mode so the point-list sections below become available.
          this.router.navigate(['/admin/programs', p.id], { replaceUrl: true });
        },
        error: (err) => { this.saving.set(false); this.error.set(err?.error?.detail?.message ?? 'Could not save. Check the program code is unique.'); },
      });
    }
  }

  // ---- Cover image ----

  onCoverFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file || !this.program) return;

    if (!/\.(png|jpe?g|webp)$/i.test(file.name)) {
      this.coverError.set('Please select a PNG, JPG, or WEBP image.');
      return;
    }
    if (file.size === 0 || file.size > 5 * 1024 * 1024) {
      this.coverError.set('Please select a non-empty image under 5 MB.');
      return;
    }

    this.coverError.set(null);
    this.coverUploading.set(true);
    this.programsService.uploadCoverImage(this.program.id, file).subscribe({
      next: (p) => { this.program = p; this.coverUploading.set(false); },
      error: (err) => { this.coverUploading.set(false); this.coverError.set(err?.error?.detail?.message ?? 'Could not upload cover image.'); },
    });
    input.value = '';
  }

  removeCoverImage(): void {
    if (!this.program) return;
    this.programsService.removeCoverImage(this.program.id).subscribe({
      next: (p) => (this.program = p),
      error: (err) => this.coverError.set(err?.error?.detail?.message ?? 'Could not remove the cover image.'),
    });
  }

  // ---- Objectives / Features / USPs / Enrollment steps — identical pattern ----

  addPoint(section: 'objectives' | 'features' | 'usps' | 'enrollmentSteps', text: string): void {
    if (!this.program) return;
    this.runDetailMutation(this.pointService(section).add(text), `Could not add that point.`);
  }

  removePoint(section: 'objectives' | 'features' | 'usps' | 'enrollmentSteps', pointId: number): void {
    if (!this.program) return;
    this.runDetailMutation(this.pointService(section).remove(pointId), `Could not remove that point.`);
  }

  private pointService(section: 'objectives' | 'features' | 'usps' | 'enrollmentSteps') {
    const id = this.program!.id;
    switch (section) {
      case 'objectives': return this.programsService.objectives(id);
      case 'features': return this.programsService.features(id);
      case 'usps': return this.programsService.usps(id);
      case 'enrollmentSteps': return this.programsService.enrollmentSteps(id);
    }
  }

  /** Every point/category/role mutation runs through here: sets detailBusy
   * (so the point-list-editor disables its Add button mid-request, instead
   * of allowing a double-click race), surfaces any failure in detailError
   * instead of swallowing it, and only reloads the program on success — the
   * exact gap that made a failed add look like "nothing happened". */
  private runDetailMutation(request: Observable<unknown>, failureMessage: string): void {
    if (!this.program) return;
    this.detailBusy.set(true);
    this.detailError.set(null);
    request.subscribe({
      next: () => { this.detailBusy.set(false); this.reloadProgram(); },
      error: (err) => {
        this.detailBusy.set(false);
        this.detailError.set(err?.error?.detail?.message ?? failureMessage);
      },
    });
  }

  private reloadProgram(): void {
    if (!this.program) return;
    this.programsService.getProgram(this.program.id).subscribe({
      next: (p) => (this.program = p),
      error: (err) => this.detailError.set(err?.error?.detail?.message ?? 'Saved, but could not refresh the list — reload the page to see it.'),
    });
  }

  // ---- Career Opportunities: categories + nested roles ----

  addCategory(): void {
    const name = this.newCategoryName.trim();
    if (!name || !this.program) return;
    this.addingCategory.set(true);
    this.detailError.set(null);
    this.programsService.addOpportunityCategory(this.program.id, name).subscribe({
      next: () => {
        this.newCategoryName = '';
        this.addingCategory.set(false);
        this.reloadProgram();
      },
      error: (err) => {
        this.addingCategory.set(false);
        this.detailError.set(err?.error?.detail?.message ?? 'Could not add that category.');
      },
    });
  }

  removeCategory(category: OpportunityCategory): void {
    if (!this.program) return;
    this.runDetailMutation(this.programsService.removeOpportunityCategory(this.program.id, category.id), 'Could not remove that category.');
  }

  addRole(category: OpportunityCategory, text: string): void {
    this.runDetailMutation(this.programsService.addOpportunityRole(category.id, text), 'Could not add that role.');
  }

  removeRole(category: OpportunityCategory, roleId: number): void {
    this.runDetailMutation(this.programsService.removeOpportunityRole(category.id, roleId), 'Could not remove that role.');
  }
}
