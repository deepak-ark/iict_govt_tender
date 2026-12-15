import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { JobsService } from '../../core/services/jobs.service';
import { JobDashboardSummary, MatchedJob } from '../../core/models/domain.models';

type SortBy = 'match' | 'priority';

/** Opportunities for the student's course and prioritised target roles. Roles the AI (DeepSeek) suggests are
 * shown with search links to the big job boards; real scraped listings keep their "View Job" link. */
@Component({
  selector: 'app-opportunities',
  standalone: true,
  imports: [CommonModule, RouterLink, FormsModule],
  templateUrl: './opportunities.component.html',
  styleUrl: './opportunities.component.scss',
})
export class OpportunitiesComponent implements OnInit {
  jobs: MatchedJob[] = [];
  summary: JobDashboardSummary | null = null;
  loading = true;
  /** The AI is working out opportunities for the target roles. */
  suggesting = signal(false);
  notice = signal<string | null>(null);
  private autoTried = false;

  roleFilter: string | null = null;
  typeFilter = '';
  sortBy: SortBy = 'match';
  open = new Set<number>();

  constructor(private jobsService: JobsService) {}

  ngOnInit(): void {
    this.load(true);
    this.loadSummary();
  }

  private load(autoSuggest = false): void {
    this.jobsService.matchedJobs().subscribe({
      next: (jobs) => {
        this.jobs = jobs;
        this.loading = false;
        // First visit with nothing AI-suggested yet: ask the AI once, automatically.
        if (autoSuggest && !this.autoTried && !jobs.some((j) => j.job.source === 'ai_suggestion')) {
          this.autoTried = true;
          this.findWithAi(false);
        }
      },
      error: () => (this.loading = false),
    });
  }

  private loadSummary(): void {
    this.jobsService.dashboardSummary().subscribe((s) => (this.summary = s));
  }

  /** "Find openings with AI" — DeepSeek suggests opportunities for the course and target roles. */
  findWithAi(force: boolean): void {
    if (this.suggesting()) return;
    this.suggesting.set(true);
    this.notice.set(null);
    this.jobsService.suggestOpportunities(force).subscribe({
      next: (res) => {
        this.suggesting.set(false);
        if (res.error) this.notice.set(res.error);
        else if (!res.generated && !res.skipped_fresh.length) this.notice.set('No opportunities could be suggested for your roles yet.');
        this.load();
        this.loadSummary();
      },
      error: () => {
        this.suggesting.set(false);
        this.notice.set('Could not fetch AI suggestions right now. Please try again.');
      },
    });
  }

  // ---- filtering / sorting
  get roles(): string[] {
    const seen = new Map<string, number>();
    for (const j of this.jobs) {
      const role = j.job.suggested_role;
      if (role && !seen.has(role)) seen.set(role, j.role_priority ?? 99);
    }
    return [...seen.entries()].sort((a, b) => a[1] - b[1]).map(([r]) => r);
  }

  /** Jobs for this role under the current type filter — the same set the list shows when the tab is selected. */
  roleCount(role: string): number {
    return this.jobs.filter(
      (j) => j.job.suggested_role === role && (!this.typeFilter || j.job.employment_type === this.typeFilter),
    ).length;
  }

  get types(): string[] {
    return [...new Set(this.jobs.map((j) => j.job.employment_type).filter((t): t is string => !!t))];
  }

  get shown(): MatchedJob[] {
    let list = this.jobs.filter(
      (j) => (!this.roleFilter || j.job.suggested_role === this.roleFilter) && (!this.typeFilter || j.job.employment_type === this.typeFilter),
    );
    list = [...list].sort((a, b) =>
      this.sortBy === 'priority'
        ? (a.role_priority ?? 99) - (b.role_priority ?? 99) || b.match_score - a.match_score
        : b.match_score - a.match_score,
    );
    return list;
  }

  isAi(m: MatchedJob): boolean {
    return m.job.source === 'ai_suggestion';
  }

  pct(n: number): number {
    return Math.round(n * 100);
  }

  /** Colour band for the match ring. */
  band(m: MatchedJob): 'high' | 'mid' | 'low' {
    const p = this.pct(m.match_score);
    return p >= 60 ? 'high' : p >= 35 ? 'mid' : 'low';
  }

  typeLabel(t: string | null): string {
    return (t ?? '').replace(/_/g, ' ');
  }

  employers(m: MatchedJob): string[] {
    return (m.job.typical_employers ?? '').split(',').map((e) => e.trim()).filter(Boolean);
  }

  toggle(m: MatchedJob): void {
    this.open.has(m.job.id) ? this.open.delete(m.job.id) : this.open.add(m.job.id);
  }

  /** Search links on the major boards for an AI-suggested role (no vacancy is claimed). */
  searchLinks(m: MatchedJob): { name: string; url: string }[] {
    const q = encodeURIComponent(m.job.job_title);
    return [
      { name: 'LinkedIn', url: `https://www.linkedin.com/jobs/search/?keywords=${q}&location=India` },
      { name: 'Naukri', url: `https://www.naukri.com/${m.job.job_title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')}-jobs` },
      { name: 'Indeed', url: `https://in.indeed.com/jobs?q=${q}` },
    ];
  }

  /** Opens a link and records that the student has looked at this opportunity, without ever touching an
   * application that has already progressed further. */
  go(m: MatchedJob, url: string): void {
    this.jobsService.markViewed(m.job.id).subscribe(() => {
      if (!m.application_status || m.application_status === 'recommended') m.application_status = 'viewed';
      this.loadSummary();
    });
    window.open(url, '_blank', 'noopener');
  }

  viewJob(m: MatchedJob): void {
    this.go(m, m.job.application_url);
  }

  markApplied(m: MatchedJob): void {
    this.jobsService.updateApplicationStatus(m.job.id, 'applied').subscribe(() => {
      m.application_status = 'applied';
      this.loadSummary();
    });
  }
}
