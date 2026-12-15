import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import {
  ExtractionRun, JobApplication, JobDashboardSummary, JobSource, MatchedJob, SchedulerConfig, SuggestionResult,
} from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class JobsService {
  private readonly base = environment.apiBaseUrl;

  constructor(private http: HttpClient) {}

  matchedJobs(minScore = 0) {
    return this.http.get<MatchedJob[]>(`${this.base}/jobs/matched?min_score=${minScore}`);
  }

  /** Asks the AI for entry-level opportunities for the student's course and prioritised target roles. */
  suggestOpportunities(force = false) {
    return this.http.post<SuggestionResult>(`${this.base}/jobs/suggest?force=${force}`, {});
  }

  updateApplicationStatus(jobId: number, status: string, remarks?: string) {
    return this.http.post(`${this.base}/jobs/${jobId}/status`, { status, remarks });
  }

  /** Fire-and-forget: called when the student clicks "View Job", before the
   * listing opens in a new tab. Never regresses a further-along application. */
  markViewed(jobId: number) {
    return this.http.post(`${this.base}/jobs/${jobId}/view`, {});
  }

  listApplications() {
    return this.http.get<JobApplication[]>(`${this.base}/jobs/applications`);
  }

  dashboardSummary() {
    return this.http.get<JobDashboardSummary>(`${this.base}/jobs/dashboard`);
  }

  // Job sources (TPA/Admin config — where the "job/source link" per program lives)
  listJobSources(programId?: number) {
    const url = programId ? `${this.base}/job-sources?program_id=${programId}` : `${this.base}/job-sources`;
    return this.http.get<JobSource[]>(url);
  }

  createJobSource(payload: { program_id: number; label: string; url: string; cron_override?: string | null }) {
    return this.http.post<JobSource>(`${this.base}/job-sources`, payload);
  }

  updateJobSource(id: number, payload: { program_id: number; label: string; url: string; cron_override?: string | null }) {
    return this.http.patch<JobSource>(`${this.base}/job-sources/${id}`, payload);
  }

  deactivateJobSource(id: number) {
    return this.http.post<JobSource>(`${this.base}/job-sources/${id}/deactivate`, {});
  }

  runNow(id: number) {
    return this.http.post<{ celery_task_id: string; job_source_id: number }>(`${this.base}/job-sources/${id}/run-now`, {});
  }

  // Extraction log
  listExtractionRuns(jobSourceId?: number, limit = 50) {
    const params = new URLSearchParams({ limit: String(limit), ...(jobSourceId ? { job_source_id: String(jobSourceId) } : {}) });
    return this.http.get<ExtractionRun[]>(`${this.base}/extraction-runs?${params.toString()}`);
  }

  // Scheduler config
  getSchedulerConfig() {
    return this.http.get<SchedulerConfig>(`${this.base}/scheduler/config`);
  }

  updateSchedulerConfig(defaultCron: string) {
    return this.http.put<SchedulerConfig>(`${this.base}/scheduler/config`, { default_cron: defaultCron });
  }
}
