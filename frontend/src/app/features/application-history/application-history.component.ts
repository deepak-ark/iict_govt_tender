import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { JobsService } from '../../core/services/jobs.service';
import { ApplicationStatusValue, JobApplication } from '../../core/models/domain.models';

const STATUS_LABELS: Record<ApplicationStatusValue, string> = {
  recommended: 'Recommended', viewed: 'Viewed', applied: 'Applied', shortlisted: 'Shortlisted',
  interview: 'Interview', selected: 'Selected', rejected: 'Rejected', withdrawn: 'Withdrawn',
};

/** The stages of a successful application, in order — drawn as a tracker on each card. */
const STAGES: ApplicationStatusValue[] = ['viewed', 'applied', 'shortlisted', 'interview', 'selected'];

type Filter = 'all' | 'viewed' | 'applied' | 'progress' | 'selected' | 'closed';

/** Every job the student has looked at or applied to, with where each one stands. The student keeps the
 * status up to date themselves — the platform never applies on their behalf. */
@Component({
  selector: 'app-application-history',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './application-history.component.html',
  styleUrl: './application-history.component.scss',
})
export class ApplicationHistoryComponent implements OnInit {
  applications: JobApplication[] = [];
  loading = true;
  statusLabels = STATUS_LABELS;
  stages = STAGES;
  statusChoices: ApplicationStatusValue[] = ['viewed', 'applied', 'shortlisted', 'interview', 'selected', 'rejected', 'withdrawn'];

  filter: Filter = 'all';
  search = '';

  /** The card whose status/notes editor is open, and its draft values. */
  editing: JobApplication | null = null;
  draftStatus: ApplicationStatusValue = 'applied';
  draftRemarks = '';
  saving = false;

  constructor(private jobsService: JobsService) {}

  ngOnInit(): void {
    this.load();
  }

  private load(): void {
    this.jobsService.listApplications().subscribe({
      next: (apps) => {
        this.applications = apps;
        this.loading = false;
      },
      error: () => (this.loading = false),
    });
  }

  channelLabel(channel: string, emailStatus = 'sent'): string {
    if (channel === 'email') return emailStatus === 'failed' ? 'e-mail to the employer is being sent' : 'e-mailed to the employer';
    return channel === 'portal' ? 'applied on the job portal' : 'shared directly';
  }

  // ---- grouping
  private inFilter(a: JobApplication, f: Filter): boolean {
    switch (f) {
      case 'viewed': return a.status === 'viewed';
      case 'applied': return a.status === 'applied';
      case 'progress': return a.status === 'shortlisted' || a.status === 'interview';
      case 'selected': return a.status === 'selected';
      case 'closed': return a.status === 'rejected' || a.status === 'withdrawn';
      default: return true;
    }
  }

  count(f: Filter): number {
    return this.applications.filter((a) => this.inFilter(a, f)).length;
  }

  get shown(): JobApplication[] {
    const q = this.search.trim().toLowerCase();
    return this.applications.filter(
      (a) => this.inFilter(a, this.filter) &&
        (!q || `${a.job.job_title} ${a.job.company_name ?? ''} ${a.job.location ?? ''}`.toLowerCase().includes(q)),
    );
  }

  // ---- tracker
  isAi(a: JobApplication): boolean {
    return a.job.source === 'ai_suggestion';
  }

  /** 'done' = reached, 'now' = where the application stands, 'todo' = still ahead. Rejected/withdrawn stop it. */
  stageState(a: JobApplication, stage: ApplicationStatusValue): 'done' | 'now' | 'todo' | 'stopped' {
    const at = STAGES.indexOf(a.status);
    const i = STAGES.indexOf(stage);
    if (a.status === 'rejected' || a.status === 'withdrawn') return stage === 'viewed' ? 'done' : 'stopped';
    if (i < at) return 'done';
    return i === at ? 'now' : 'todo';
  }

  // ---- status editor
  edit(a: JobApplication): void {
    this.editing = a;
    this.draftStatus = a.status === 'recommended' ? 'viewed' : a.status;
    this.draftRemarks = a.remarks ?? '';
  }

  cancel(): void {
    this.editing = null;
  }

  save(): void {
    const a = this.editing;
    if (!a || this.saving) return;
    this.saving = true;
    this.jobsService.updateApplicationStatus(a.job.id, this.draftStatus, this.draftRemarks.trim() || undefined).subscribe({
      next: () => {
        this.saving = false;
        this.editing = null;
        this.load();
      },
      error: () => (this.saving = false),
    });
  }
}
