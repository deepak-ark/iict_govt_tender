import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { environment } from '../../../environments/environment';

export interface FinderTarget { name: string; open_jobs: number; }
export interface FinderProgram {
  id: number; name: string; targets: FinderTarget[];
  last_run_at: string | null; last_run_status: string | null; last_run_new: number; providers: string[];
}
export interface EmployerInfo {
  company_id: number; name: string; website: string | null; domain: string | null;
  emails: { email: string; source: 'saved' | 'website' | 'posting'; kind: 'hr' | 'general' | 'other' | null; page: string | null }[];
  best_email: string | null; contact_name: string | null; contact_title: string | null; phone: string | null;
  phone_source: 'saved' | 'website' | 'posting' | null;
  enrichment_status: 'found' | 'none' | 'failed' | null; enrichment_note: string | null; enriched_at: string | null;
}
export interface FinderOpening {
  employers: EmployerInfo[];
  id: number; job_title: string; company_name: string | null; job_target: string | null; location: string | null;
  work_mode: string | null; employment_type: string | null; experience_required: string | null;
  salary_min: number | null; salary_max: number | null; posted_at: string | null; description: string | null;
  application_url: string; source: string; is_live: boolean; attribution: string | null; typical_employers: string | null;
  company_id: number | null; company_website: string | null; company_domain: string | null;
  contact_email: string | null; contact_email_source: 'saved' | 'website' | 'posting' | null; contact_emails: string[];
  contact_email_info: { email: string; source: 'saved' | 'website' | 'posting'; kind: 'hr' | 'general' | 'other' | null; page: string | null }[];
  contact_name: string | null; contact_title: string | null; contact_phone: string | null; contact_phone_source: 'saved' | 'website' | 'posting' | null;
  enrichment_status: 'found' | 'none' | 'failed' | null; enrichment_note: string | null; enriched_at: string | null; enrichment_pages: string[];
  required_skills: string[]; preferred_skills: string[]; portal: string | null; shared_count: number; last_seen_at: string | null;
}
export interface EmployerDetails {
  company_name?: string | null; website?: string | null; contact_name?: string | null;
  contact_email?: string | null; contact_phone?: string | null;
}
export interface EligibleStudent {
  id: number; name: string; student_code: string; batch_name: string | null; email: string | null; match_score: number;
  matched_skills: string[]; missing_skills: string[]; role_priority: number | null; target_match: boolean;
  has_resume: boolean; resume_id: number | null; resume_created_at: string | null; already_shared: boolean;
}
export interface SubmissionStudent {
  id: number; student_id: number; name: string; student_code: string; match_score: number | null; status: string;
  employer_response: string | null; responded_at: string | null; has_resume: boolean;
}
export interface Submission {
  id: number; job_id: number; job_title: string; company_name: string | null; application_url: string; program_id: number;
  program_name: string; job_target: string; channel: 'email' | 'portal' | 'manual'; employer_email: string | null;
  submitted_by: string; submitted_at: string; email_status: 'sent' | 'failed' | 'not_applicable'; email_error: string | null; students: SubmissionStudent[];
  employer_name: string | null; employer_domain: string | null; employer_phone: string | null; employer_contact_name: string | null;
  employer_website: string | null; employer_contact_email: string | null;
}
/** A public education-domain tender / bid / RFP found on the internet for the keyword typed in "Search openings". */
export interface TenderResult {
  title: string; url: string; snippet: string; source: string; published_at: string | null;
  kind: 'web' | 'news' | 'ai'; education_match: boolean; tender_site: boolean;
  /** Filled in by the AI search when the result states it. */
  organization?: string | null; location?: string | null; closing_date?: string | null; value?: string | null;
  reference_no?: string | null; status?: 'open' | 'closed' | 'unknown';
  /** Set by the tender pipeline (Claude AI -> OpenAI -> web search). */
  id?: number; potential?: TenderPotential; potential_reason?: string | null; found_by?: TenderSourceCode[];
}
export type TenderPotential = 'high' | 'medium' | 'low';
export type TenderSourceCode = 'claude' | 'openai' | 'web';
export interface TenderSourceStatus {
  code: TenderSourceCode; label: string; status: 'pending' | 'ok' | 'failed'; count: number; error: string | null;
}
/** One tender search: runs in the background, stored in the database and e-mailed to the tender recipients. */
export interface TenderRun {
  id: number; keyword: string; status: 'running' | 'success' | 'partial' | 'failed';
  stage: 'claude' | 'openai' | 'web' | 'dedupe' | 'categorise' | 'email' | 'done';
  error_message: string | null; started_at: string; finished_at: string | null; sources: TenderSourceStatus[];
  total_found: number; duplicates_removed: number; counts: Record<TenderPotential, number>;
  email: { status: 'pending' | 'sent' | 'partial' | 'failed' | 'skipped'; sent: number; error: string | null };
  /** Only on GET /runs/{id}: the listing, high potential first. */
  groups?: { potential: TenderPotential; tenders: TenderResult[] }[];
}
export type TenderSendAs = 'to' | 'cc';
export interface TenderRecipient { id: number; email: string; name: string | null; is_active: boolean; send_as: TenderSendAs; }
export interface FinderConfig { cron: string; timezone: string; live_providers: string[]; email_provider: string; }
export interface FinderRun {
  id: number; program_id: number; trigger: string; status: string; started_at: string; finished_at: string | null;
  providers: string | null; jobs_new: number; jobs_updated: number; error_message: string | null;
}
export interface SubmissionPayload {
  job_id: number; job_target: string; student_ids: number[]; channel: 'email' | 'portal' | 'manual';
  employer_email?: string | null; subject?: string | null; message?: string | null; company_id?: number | null;
}

/** TPO workflow: AI Job Finder -> choose students -> share resumes -> track the outcome. */
@Injectable({ providedIn: 'root' })
export class JobFinderService {
  private readonly base = `${environment.apiBaseUrl}/job-finder`;
  constructor(private http: HttpClient) {}

  programs() { return this.http.get<FinderProgram[]>(`${this.base}/programs`); }
  config() { return this.http.get<FinderConfig>(`${this.base}/config`); }
  runs(programId: number) { return this.http.get<FinderRun[]>(`${this.base}/runs`, { params: { program_id: programId, limit: 5 } }); }

  openings(programId: number, jobTarget?: string | null, q?: string) {
    let params = new HttpParams().set('program_id', programId);
    if (jobTarget) params = params.set('job_target', jobTarget);
    if (q) params = params.set('q', q);
    return this.http.get<FinderOpening[]>(`${this.base}/openings`, { params });
  }

  /** Starts a tender search (Claude AI -> OpenAI -> web search) in the background; poll tenderRun() for progress. */
  startTenderSearch(q: string) { return this.http.post<TenderRun>(`${this.base}/tenders/search`, { q }); }
  tenderRun(id: number) { return this.http.get<TenderRun>(`${this.base}/tenders/runs/${id}`); }
  tenderRuns(limit = 8) { return this.http.get<TenderRun[]>(`${this.base}/tenders/runs`, { params: { limit } }); }
  resendTenderEmail(id: number) { return this.http.post<TenderRun>(`${this.base}/tenders/runs/${id}/email`, {}); }

  tenderRecipients() { return this.http.get<TenderRecipient[]>(`${this.base}/tenders/recipients`); }
  addTenderRecipient(email: string, name: string | null, send_as: TenderSendAs) {
    return this.http.post<TenderRecipient>(`${this.base}/tenders/recipients`, { email, name, send_as });
  }
  updateTenderRecipient(id: number, changes: Partial<Pick<TenderRecipient, 'is_active' | 'name' | 'send_as'>>) {
    return this.http.patch<TenderRecipient>(`${this.base}/tenders/recipients/${id}`, changes);
  }
  deleteTenderRecipient(id: number) { return this.http.delete<{ deleted: boolean }>(`${this.base}/tenders/recipients/${id}`); }

  fetchNow(programId: number, force = true) {
    return this.http.post<{ queued: boolean; task_id?: string }>(`${this.base}/fetch`, { program_id: programId, force });
  }

  students(jobId: number, jobTarget: string) {
    return this.http.get<EligibleStudent[]>(`${this.base}/openings/${jobId}/students`, { params: { job_target: jobTarget } });
  }

  /** Looks the employer up on its own website (contact / careers pages) and lets the AI pick the HR details. */
  enrichEmployer(jobId: number) {
    return this.http.post<FinderOpening>(`${this.base}/openings/${jobId}/employer/enrich`, {});
  }

  enrichCompany(companyId: number) {
    return this.http.post<EmployerInfo>(`${this.base}/employers/${companyId}/enrich`, {});
  }

  saveCompany(companyId: number, body: EmployerDetails) {
    return this.http.put<EmployerInfo>(`${this.base}/employers/${companyId}`, body);
  }

  /** The AI writes the covering e-mail (subject + message) for the chosen job target. */
  draftEmail(body: { job_id: number; job_target: string; student_ids: number[]; company_id?: number | null }) {
    return this.http.post<{ subject: string; message: string; ai: boolean }>(`${this.base}/email-draft`, body);
  }

  saveEmployer(jobId: number, body: EmployerDetails) {
    return this.http.put<FinderOpening>(`${this.base}/openings/${jobId}/employer`, body);
  }

  submit(payload: SubmissionPayload) { return this.http.post<Submission>(`${this.base}/submissions`, payload); }

  submissions(programId?: number | null, status?: string) {
    let params = new HttpParams();
    if (programId) params = params.set('program_id', programId);
    if (status) params = params.set('status', status);
    return this.http.get<Submission[]>(`${this.base}/submissions`, { params });
  }

  updateStudent(rowId: number, body: { status?: string; employer_response?: string }) {
    return this.http.patch<Submission>(`${this.base}/submissions/students/${rowId}`, body);
  }

  /** Sends again an e-mail that could not be delivered (optionally to a corrected address). */
  resend(id: number, employerEmail?: string) {
    return this.http.post<Submission>(`${this.base}/submissions/${id}/resend`, { employer_email: employerEmail ?? null });
  }

  deleteSubmission(id: number) { return this.http.delete(`${this.base}/submissions/${id}`); }
}
