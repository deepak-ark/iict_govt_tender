import { Component, EventEmitter, Input, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { GeneratedResume, SkillEntry, StudentFullDetail } from '../../core/models/domain.models';
import { istMonthLabel } from '../../core/utils/ist';

/** The complete read-only picture of one student - profile, links, education, skills, projects, experience,
 * certifications, awards and generated resumes - as clearly separated, colour-edged sections. Used by the
 * Resume Review popup and the Students list popup. Web addresses are never printed: each link is a View button. */
@Component({
  selector: 'app-student-detail',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './student-detail.component.html',
  styleUrl: './student-detail.component.scss',
})
export class StudentDetailComponent {
  @Input() detail: StudentFullDetail | null = null;
  @Output() viewResume = new EventEmitter<GeneratedResume>();
  @Output() downloadResume = new EventEmitter<GeneratedResume>();

  get softwareSkills(): SkillEntry[] {
    return (this.detail?.skills ?? []).filter((s) => s.kind === 'software');
  }

  get softSkills(): SkillEntry[] {
    return (this.detail?.skills ?? []).filter((s) => s.kind === 'soft');
  }

  links(p: StudentFullDetail['profile']): { label: string; url: string | null }[] {
    return [
      { label: 'LinkedIn', url: p.linkedin_url }, { label: 'Portfolio', url: p.portfolio_url },
      { label: 'GitHub', url: p.github_url }, { label: 'Behance', url: p.behance_url },
      { label: 'ArtStation', url: p.artstation_url }, { label: 'YouTube', url: p.youtube_url },
    ];
  }

  open(url: string | null): void {
    if (url) window.open(url, '_blank', 'noopener');
  }

  /** "2024-05" / "2024-05-01" -> "May 2024"; anything unparseable is shown as is. */
  month(value: string | null | undefined): string {
    if (!value) return '—';
    return istMonthLabel(value);
  }

  place(city?: string | null, state?: string | null): string {
    return [city, state].filter((x) => !!x).join(', ') || '—';
  }

  statusLabel(status: string): string {
    return status.replace(/_/g, ' ');
  }
}
