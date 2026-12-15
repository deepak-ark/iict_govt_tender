import { Component, ElementRef, HostListener, OnDestroy, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { IST_TIME_ZONE } from '../../core/utils/ist';
import { FormsModule } from '@angular/forms';
import {
  EligibleStudent, EmployerDetails, EmployerInfo, FinderConfig, FinderOpening, FinderProgram, FinderRun, JobFinderService, Submission, SubmissionStudent,
  TenderPotential, TenderRecipient, TenderResult, TenderRun, TenderSendAs,
} from '../../core/services/job-finder.service';

type Tab = 'find' | 'submissions';
type Channel = 'email' | 'portal' | 'manual';

export const STATUS_OPTIONS = ['applied', 'shortlisted', 'interview', 'selected', 'rejected', 'withdrawn'];

/**
 * TPO workflow. Find jobs: pick a programme and one of its job targets, see the openings the AI Job Finder collected
 * (refreshed every midnight IST). Share: choose the matching students, then e-mail their resumes to the employer or
 * record an application made on the job portal. Submissions: track status and the employer's response.
 */
@Component({
  selector: 'app-job-finder',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './job-finder.component.html',
  styleUrl: './job-finder.component.scss',
})
export class JobFinderComponent implements OnInit, OnDestroy {
  tab: Tab = 'find';
  programs: FinderProgram[] = [];
  config: FinderConfig | null = null;
  programId: number | null = null;
  target: string | null = null;
  search = '';
  openings: FinderOpening[] = [];
  loading = true;
  loadingOpenings = false;
  fetching = signal(false);
  notice = signal<string | null>(null);
  /** 'warn' when something was saved but needs attention (e.g. an e-mail that could not be sent). */
  noticeKind = signal<'ok' | 'warn'>('ok');
  resending = signal<number | null>(null);
  expanded = new Set<number>();
  runs: FinderRun[] = [];
  private poll?: ReturnType<typeof setInterval>;

  // ---- education tenders: Claude AI -> OpenAI -> web search, de-duplicated, graded by potential, stored and e-mailed
  tenders: TenderResult[] = [];
  tenderQuery = '';
  searchingTenders = signal(false);
  tenderError = signal<string | null>(null);
  private tenderSeq = 0;
  tenderRun: TenderRun | null = null;
  tenderGroups: { potential: TenderPotential; tenders: TenderResult[] }[] = [];
  recentTenderRuns: TenderRun[] = [];
  private tenderPoll?: ReturnType<typeof setTimeout>;
  readonly potentialLabels: Record<TenderPotential, string> = {
    high: 'High potential', medium: 'Medium potential', low: 'Low potential',
  };
  readonly sourceLabels: Record<string, string> = { claude: 'Claude AI', openai: 'OpenAI', web: 'Web search' };
  readonly stageLabels: Record<string, string> = {
    claude: 'Claude AI is searching the web…', openai: 'OpenAI is searching the web…', web: 'Running web search…',
    dedupe: 'Removing duplicates…', categorise: 'Grading tenders by potential…', email: 'Saving and e-mailing the listing…',
    done: 'Done',
  };

  // ---- who receives every tender listing by e-mail
  recipients: TenderRecipient[] = [];
  showRecipients = false;
  recipientEmail = '';
  recipientName = '';
  recipientSendAs: TenderSendAs = 'to';
  recipientError = signal<string | null>(null);
  savingRecipient = signal(false);
  resendingTenderEmail = signal(false);

  // ---- share dialog
  readonly statusOptions = STATUS_OPTIONS;
  share: FinderOpening | null = null;
  shareTarget = '';
  students: EligibleStudent[] = [];
  loadingStudents = false;
  studentSearch = '';
  selected = new Set<number>();
  channel: Channel = 'email';
  employerEmail = '';
  subject = '';
  message = '';
  submitting = signal(false);
  shareError = signal<string | null>(null);

  // ---- submissions
  submissions: Submission[] = [];
  loadingSubs = false;
  subProgram: number | null = null;
  subStatus = '';
  openSubs = new Set<number>();
  savingRow = signal<number | null>(null);
  responseDraft: Record<number, string> = {};

  dropdownOpen = false;

  // ---- AI-written e-mail
  drafting = signal(false);
  draftNote = signal<string | null>(null);
  /** The TPO has edited the subject or message themselves, so a new job target must not overwrite it. */
  draftDirty = false;
  private draftSeq = 0;
  infoDismissed = false;

  // ---- employer contact details (shown on each opening; the TPO can add or correct them)
  editingEmployer: number | null = null;
  employerDraft: EmployerDetails = {};
  employerError = signal<string | null>(null);
  savingEmployer = signal(false);
  copied = signal<string | null>(null);
  enriching = signal<number | null>(null);

  // ---- employers captured for AI-suggested openings (the companies that typically hire for the role)
  enrichingCompany = signal<number | null>(null);
  editingCompany: number | null = null;
  companyDraft: EmployerDetails = {};
  companyError = signal<string | null>(null);
  showAllEmployers = new Set<number>();
  shareEmployerId: number | null = null;

  constructor(private api: JobFinderService, private host: ElementRef<HTMLElement>) {}

  /** Closes the student dropdown when the click lands outside it. */
  @HostListener('document:click', ['$event'])
  onDocumentClick(e: Event): void {
    if (this.dropdownOpen && !(e.target as HTMLElement).closest?.('.jf-multi')) this.dropdownOpen = false;
  }

  ngOnInit(): void {
    this.api.config().subscribe((c) => (this.config = c));
    this.api.programs().subscribe({
      next: (p) => {
        this.programs = p;
        this.loading = false;
        if (p.length) this.selectProgram(p[0].id);
      },
      error: () => (this.loading = false),
    });
    this.loadSubmissions();
    this.loadRecentTenderRuns();
    this.api.tenderRecipients().subscribe({ next: (r) => (this.recipients = r), error: () => {} });
  }

  ngOnDestroy(): void {
    if (this.poll) clearInterval(this.poll);
    if (this.tenderPoll) clearTimeout(this.tenderPoll);
  }

  get program(): FinderProgram | undefined {
    return this.programs.find((p) => p.id === this.programId);
  }

  get totalOpen(): number {
    return (this.program?.targets ?? []).reduce((n, t) => n + t.open_jobs, 0);
  }

  get liveMode(): boolean {
    return (this.config?.live_providers.length ?? 0) > 0;
  }

  selectProgram(id: number | string): void {
    this.programId = Number(id);
    this.target = null;
    this.loadOpenings();
    this.api.runs(this.programId).subscribe((r) => (this.runs = r));
  }

  selectTarget(name: string | null): void {
    this.target = name;
    this.loadOpenings();
  }

  loadOpenings(): void {
    if (!this.programId) return;
    this.loadingOpenings = true;
    // The search box now drives the education tender search, so it no longer filters the openings.
    this.api.openings(this.programId, this.target).subscribe({
      next: (o) => {
        this.openings = o;
        this.loadingOpenings = false;
      },
      error: () => (this.loadingOpenings = false),
    });
  }

  /**
   * Starts a tender search on the server (Claude AI, then OpenAI, then web search; duplicates removed; graded high /
   * medium / low; stored and e-mailed) and polls it until it has finished.
   */
  searchTenders(): void {
    const q = this.search.trim();
    if (!q) {
      this.tenderError.set('Type a keyword to search education tenders, e.g. “smart classroom” or “ICT lab”.');
      return;
    }
    const seq = ++this.tenderSeq;
    this.stopTenderPoll();
    this.tenderQuery = q;
    this.tenderError.set(null);
    this.tenders = [];
    this.tenderGroups = [];
    this.tenderRun = null;
    this.searchingTenders.set(true);
    this.api.startTenderSearch(q).subscribe({
      next: (run) => {
        if (seq !== this.tenderSeq) return;
        this.tenderRun = run;
        this.pollTenderRun(run.id, seq);
      },
      error: (err) => {
        if (seq !== this.tenderSeq) return;
        this.searchingTenders.set(false);
        this.tenderError.set(err?.error?.detail?.message ?? 'Could not search tenders right now. Please try again.');
      },
    });
  }

  /** Opens a stored search (from "Recent searches"). */
  openTenderRun(run: TenderRun): void {
    const seq = ++this.tenderSeq;
    this.stopTenderPoll();
    this.search = run.keyword;
    this.tenderQuery = run.keyword;
    this.tenderError.set(null);
    this.searchingTenders.set(true);
    this.pollTenderRun(run.id, seq);
  }

  private pollTenderRun(id: number, seq: number, failures = 0): void {
    this.api.tenderRun(id).subscribe({
      next: (run) => {
        if (seq !== this.tenderSeq) return;
        this.applyTenderRun(run);
        if (run.status === 'running') {
          this.tenderPoll = setTimeout(() => this.pollTenderRun(id, seq), 3000);
          return;
        }
        this.searchingTenders.set(false);
        this.loadRecentTenderRuns();
      },
      error: (err) => {
        if (seq !== this.tenderSeq) return;
        if (failures < 3) {  // a dropped poll should not end a search that is still running on the server
          this.tenderPoll = setTimeout(() => this.pollTenderRun(id, seq, failures + 1), 5000);
          return;
        }
        this.searchingTenders.set(false);
        this.tenderError.set(err?.error?.detail?.message ?? 'Lost track of the tender search. Open it again from Recent searches.');
      },
    });
  }

  private applyTenderRun(run: TenderRun): void {
    this.tenderRun = run;
    this.tenderGroups = (run.groups ?? []).filter((g) => g.tenders.length);
    this.tenders = this.tenderGroups.flatMap((g) => g.tenders);
    this.tenderError.set(run.status === 'failed' ? run.error_message || 'The tender search failed. Please try again.' : null);
  }

  private stopTenderPoll(): void {
    if (this.tenderPoll) clearTimeout(this.tenderPoll);
    this.tenderPoll = undefined;
  }

  private loadRecentTenderRuns(): void {
    this.api.tenderRuns(8).subscribe({ next: (r) => (this.recentTenderRuns = r), error: () => {} });
  }

  clearTenders(): void {
    this.tenderSeq++;
    this.stopTenderPoll();
    this.search = '';
    this.tenderQuery = '';
    this.tenders = [];
    this.tenderGroups = [];
    this.tenderRun = null;
    this.tenderError.set(null);
    this.searchingTenders.set(false);
  }

  resendTenderEmail(): void {
    if (!this.tenderRun) return;
    this.resendingTenderEmail.set(true);
    this.api.resendTenderEmail(this.tenderRun.id).subscribe({
      next: (run) => {
        this.resendingTenderEmail.set(false);
        if (this.tenderRun?.id === run.id) this.tenderRun = { ...this.tenderRun, email: run.email };
        this.showNotice(run.email.status === 'sent' ? `Tender listing e-mailed to ${run.email.sent} recipient(s).`
          : run.email.error || 'The listing could not be e-mailed.', run.email.status === 'sent' ? 'ok' : 'warn');
      },
      error: (err) => {
        this.resendingTenderEmail.set(false);
        this.showNotice(err?.error?.detail?.message ?? 'The listing could not be e-mailed.', 'warn');
      },
    });
  }

  addRecipient(): void {
    const email = this.recipientEmail.trim();
    if (!email) {
      this.recipientError.set('Enter an e-mail address.');
      return;
    }
    this.savingRecipient.set(true);
    this.recipientError.set(null);
    this.api.addTenderRecipient(email, this.recipientName.trim() || null, this.recipientSendAs).subscribe({
      next: (r) => {
        this.savingRecipient.set(false);
        this.recipients = this.sortRecipients([...this.recipients, r]);
        this.recipientEmail = '';
        this.recipientName = '';
      },
      error: (err) => {
        this.savingRecipient.set(false);
        this.recipientError.set(err?.error?.detail?.message ?? 'Could not add this recipient.');
      },
    });
  }

  toggleRecipient(r: TenderRecipient): void {
    this.api.updateTenderRecipient(r.id, { is_active: !r.is_active }).subscribe({
      next: (u) => (this.recipients = this.recipients.map((x) => (x.id === u.id ? u : x))),
      error: (err) => this.recipientError.set(err?.error?.detail?.message ?? 'Could not update this recipient.'),
    });
  }

  /** Moves a recipient between To and Cc. */
  toggleSendAs(r: TenderRecipient): void {
    this.api.updateTenderRecipient(r.id, { send_as: r.send_as === 'cc' ? 'to' : 'cc' }).subscribe({
      next: (u) => (this.recipients = this.sortRecipients(this.recipients.map((x) => (x.id === u.id ? u : x)))),
      error: (err) => this.recipientError.set(err?.error?.detail?.message ?? 'Could not update this recipient.'),
    });
  }

  private sortRecipients(list: TenderRecipient[]): TenderRecipient[] {
    return list.sort((a, b) => (a.send_as === b.send_as ? a.email.localeCompare(b.email) : a.send_as === 'to' ? -1 : 1));
  }

  get activeToRecipients(): number {
    return this.recipients.filter((r) => r.is_active && r.send_as !== 'cc').length;
  }

  removeRecipient(r: TenderRecipient): void {
    if (!confirm(`Stop e-mailing tender listings to ${r.email}?`)) return;
    this.api.deleteTenderRecipient(r.id).subscribe({
      next: () => (this.recipients = this.recipients.filter((x) => x.id !== r.id)),
      error: (err) => this.recipientError.set(err?.error?.detail?.message ?? 'Could not remove this recipient.'),
    });
  }

  private showNotice(message: string, kind: 'ok' | 'warn'): void {
    this.noticeKind.set(kind);
    this.notice.set(message);
  }

  get activeRecipients(): number {
    return this.recipients.filter((r) => r.is_active).length;
  }

  refreshPrograms(): void {
    this.api.programs().subscribe((p) => (this.programs = p));
  }

  fetchNow(): void {
    if (!this.programId || this.fetching()) return;
    this.fetching.set(true);
    this.notice.set(null);
    const programId = this.programId;
    const before = this.runs[0]?.id ?? 0;
    this.api.fetchNow(programId, true).subscribe({
      next: () => {
        // The fetch runs on the worker; look for its run record until it finishes.
        let tries = 0;
        this.poll = setInterval(() => {
          tries++;
          this.api.runs(programId).subscribe((r) => {
            const latest = r[0];
            if ((latest && latest.id > before && latest.finished_at) || tries > 40) {
              clearInterval(this.poll);
              this.fetching.set(false);
              this.runs = r;
              this.refreshPrograms();
              this.loadOpenings();
              if (latest && latest.id > before) {
                this.notice.set(
                  latest.status === 'failed'
                    ? `The fetch failed: ${latest.error_message ?? 'unknown error'}`
                    : `Fetched ${latest.jobs_new} new opening${latest.jobs_new === 1 ? '' : 's'}${latest.error_message ? ` (some targets reported issues: ${latest.error_message})` : ''}.`,
                );
              } else this.notice.set('The fetch is taking longer than expected. It will finish in the background; refresh in a moment.');
            }
          });
        }, 3000);
      },
      error: (err) => {
        this.fetching.set(false);
        this.notice.set(err?.error?.detail?.message ?? 'Could not start the fetch.');
      },
    });
  }

  toggle(id: number): void {
    this.expanded.has(id) ? this.expanded.delete(id) : this.expanded.add(id);
  }

  hasLongDescription(description: string): boolean {
    return this.descriptionWords(description).length > 35;
  }

  previewDescription(description: string): string {
    const words = this.descriptionWords(description);
    return words.length > 35 ? `${words.slice(0, 35).join(' ')}…` : description;
  }

  private descriptionWords(description: string): string[] {
    return description.trim().split(/\s+/).filter(Boolean);
  }

  hasContact(o: FinderOpening): boolean {
    return !!(o.contact_emails.length || o.contact_phone || o.contact_name || o.company_website || o.company_domain);
  }

  editEmployer(o: FinderOpening): void {
    this.editingEmployer = o.id;
    this.employerError.set(null);
    this.employerDraft = {
      company_name: o.company_name ?? '', website: o.company_website ?? (o.company_domain ? 'https://' + o.company_domain : ''),
      contact_name: o.contact_name ?? '', contact_email: o.contact_email ?? '', contact_phone: o.contact_phone ?? '',
    };
  }

  saveEmployer(o: FinderOpening): void {
    this.savingEmployer.set(true);
    this.employerError.set(null);
    this.api.saveEmployer(o.id, this.employerDraft).subscribe({
      next: (updated) => {
        Object.assign(o, updated);
        this.savingEmployer.set(false);
        this.editingEmployer = null;
        this.notice.set(`Employer details saved${updated.company_name ? ' for ' + updated.company_name : ''}. They are reused for all of this employer's openings.`);
        this.loadOpenings();
      },
      error: (err) => {
        this.savingEmployer.set(false);
        this.employerError.set(err?.error?.detail?.message ?? 'Could not save the employer details.');
      },
    });
  }

  /** Opens the TPO's own mail app with a ready application message (resumes are attached via "Select students & share"). */
  mailtoApply(o: FinderOpening): string {
    const subject = encodeURIComponent(`Application for ${o.job_title} - IICT candidates`);
    const body = encodeURIComponent(`Dear Hiring Team,\n\nWe would like to put forward candidates from the Indian Institute of Creative Technologies (IICT) for the ${o.job_title} opening${o.company_name ? ' at ' + o.company_name : ''}.\n\nRegards,\nIICT Training & Placement`);
    return `mailto:${o.contact_email}?subject=${subject}&body=${body}`;
  }

  copy(text: string): void {
    navigator.clipboard?.writeText(text).then(() => {
      this.copied.set(text);
      setTimeout(() => this.copied() === text && this.copied.set(null), 1500);
    });
  }

  dismissInfo(): void {
    this.infoDismissed = true;
  }

  /** Two-letter avatar text for an employer name. */
  initials(name: string | null | undefined): string {
    const words = (name ?? '').replace(/[^A-Za-z0-9 ]/g, ' ').split(' ').filter(Boolean);
    if (!words.length) return '?';
    return (words.length === 1 ? words[0].slice(0, 2) : words[0][0] + words[1][0]).toUpperCase();
  }

  typeLabel(t: string | null): string {
    return t ? t.replace('_', ' ') : '';
  }

  /** Job pages state this however they like ("3 days ago", "Posted Jan 5", an ISO date). Dates are shown in IST; anything else as written. */
  postedLabel(value: string): string {
    if (!/^\d{4}-\d{2}-\d{2}/.test(value)) return value;
    const d = new Date(value);
    return isNaN(d.getTime()) ? value : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: IST_TIME_ZONE });
  }

  salary(o: FinderOpening): string {
    if (!o.salary_min && !o.salary_max) return '';
    const f = (n: number) => '₹' + Math.round(n).toLocaleString('en-IN');
    return o.salary_min && o.salary_max ? `${f(o.salary_min)} – ${f(o.salary_max)}` : f((o.salary_min ?? o.salary_max)!);
  }

  // ------------------------------------------------------------------ share dialog
  openShare(job: FinderOpening, employer?: EmployerInfo): void {
    this.share = job;
    this.shareEmployerId = job.company_id ?? employer?.company_id ?? (job.employers.length === 1 ? job.employers[0].company_id : null);
    this.shareTarget = job.job_target ?? this.program?.targets[0]?.name ?? '';
    this.selected = new Set();
    this.studentSearch = '';
    this.channel = 'email';
    this.employerEmail = job.contact_email ?? this.shareEmployer?.best_email ?? '';
    this.dropdownOpen = false;
    this.subject = `IICT candidates for ${job.job_title}`;
    this.message = '';
    this.draftDirty = false;
    this.draftNote.set(null);
    this.shareError.set(null);
    this.loadStudents();
    this.generateDraft();
  }

  /** The AI writes the subject and message for the selected job target (and the students picked so far). */
  generateDraft(): void {
    if (!this.share || !this.shareTarget) return;
    const job = this.share;
    const seq = ++this.draftSeq;
    this.drafting.set(true);
    this.draftNote.set(null);
    this.api.draftEmail({ job_id: job.id, job_target: this.shareTarget, student_ids: [...this.selected], company_id: this.shareEmployerId }).subscribe({
      next: (d) => {
        if (seq !== this.draftSeq || this.share !== job) return; // a newer request or another dialog superseded this one
        this.subject = d.subject;
        this.message = d.message;
        this.draftDirty = false;
        this.drafting.set(false);
        this.draftNote.set(d.ai ? 'Written by AI for this job target. Review and edit before sending.' : 'The AI was unavailable, so the standard wording was used. You can edit it.');
      },
      error: () => {
        if (seq !== this.draftSeq) return;
        this.drafting.set(false);
        this.draftNote.set('Could not draft the e-mail. Write your own, or leave it empty and the AI will write it when you send.');
      },
    });
  }

  /** Job target changed: reload the students and, unless the TPO wrote their own text, redraft the e-mail for it. */
  onTargetChange(): void {
    this.loadStudents();
    if (!this.draftDirty) this.generateDraft();
  }

  markDraftEdited(): void {
    this.draftDirty = true;
  }

  /** Only a click on the dimmed backdrop itself closes the dialog. */
  onOverlayClick(e: MouseEvent): void {
    if (e.target === e.currentTarget) this.closeShare();
  }

  closeShare(): void {
    this.share = null;
  }

  loadStudents(): void {
    if (!this.share || !this.shareTarget) return;
    this.loadingStudents = true;
    this.api.students(this.share.id, this.shareTarget).subscribe({
      next: (s) => {
        this.students = s;
        this.selected = new Set([...this.selected].filter((id) => s.some((x) => x.id === id && !x.already_shared)));
        this.loadingStudents = false;
      },
      error: () => (this.loadingStudents = false),
    });
  }

  get filteredStudents(): EligibleStudent[] {
    const q = this.studentSearch.trim().toLowerCase();
    return q ? this.students.filter((s) => s.name.toLowerCase().includes(q) || s.student_code.toLowerCase().includes(q)) : this.students;
  }

  canPick(s: EligibleStudent): boolean {
    return !s.already_shared && (this.channel !== 'email' || s.has_resume);
  }

  get selectedStudents(): EligibleStudent[] {
    return this.students.filter((s) => this.selected.has(s.id));
  }

  removeStudent(id: number): void {
    this.selected.delete(id);
  }

  get pickableCount(): number {
    return this.students.filter((s) => this.canPick(s)).length;
  }

  emailSourceLabel(o: FinderOpening): string {
    return o.contact_email_source === 'saved' ? 'saved for this company'
      : o.contact_email_source === 'website' ? 'found on the company website' : 'found in the posting';
  }

  visibleEmployers(o: FinderOpening): EmployerInfo[] {
    return this.showAllEmployers.has(o.id) ? o.employers : o.employers.slice(0, 3);
  }

  toggleEmployers(o: FinderOpening): void {
    this.showAllEmployers.has(o.id) ? this.showAllEmployers.delete(o.id) : this.showAllEmployers.add(o.id);
  }

  private replaceEmployer(updated: EmployerInfo): void {
    for (const job of this.openings) {
      const i = job.employers.findIndex((e) => e.company_id === updated.company_id);
      if (i >= 0) job.employers[i] = updated;
    }
  }

  enrichEmployerRow(e: EmployerInfo): void {
    if (this.enrichingCompany() !== null) return;
    this.enrichingCompany.set(e.company_id);
    this.api.enrichCompany(e.company_id).subscribe({
      next: (u) => {
        this.replaceEmployer(u);
        this.enrichingCompany.set(null);
        this.notice.set(u.enrichment_status === 'found' ? `Found contact details for ${u.name}.` : u.enrichment_note ?? `No contact details found for ${u.name}.`);
      },
      error: (err) => {
        this.enrichingCompany.set(null);
        this.notice.set(err?.error?.detail?.message ?? 'The automatic lookup failed. Please try again.');
      },
    });
  }

  editCompany(e: EmployerInfo): void {
    this.editingCompany = e.company_id;
    this.companyError.set(null);
    this.companyDraft = {
      website: e.website ?? '', contact_name: e.contact_name ?? '', contact_email: e.best_email ?? '', contact_phone: e.phone ?? '',
    };
  }

  saveCompany(e: EmployerInfo): void {
    this.api.saveCompany(e.company_id, this.companyDraft).subscribe({
      next: (u) => {
        this.replaceEmployer(u);
        this.editingCompany = null;
        this.notice.set(`Contact details saved for ${u.name}.`);
        this.loadOpenings();
      },
      error: (err) => this.companyError.set(err?.error?.detail?.message ?? 'Could not save the employer details.'),
    });
  }

  /** The employer chosen in the share dialog (for openings that have several captured employers). */
  get shareEmployer(): EmployerInfo | null {
    return this.share?.employers.find((e) => e.company_id === this.shareEmployerId) ?? null;
  }

  onShareEmployerChange(): void {
    const e = this.shareEmployer;
    this.employerEmail = e?.best_email ?? '';
    if (!this.draftDirty) this.generateDraft();
  }

  /** Short label for one e-mail: where it came from and what kind of mailbox it is. */
  infoLabel(i: FinderOpening['contact_email_info'][number]): string {
    const kind = i.kind === 'hr' ? 'HR / careers' : i.kind === 'general' ? 'general' : '';
    const src = i.source === 'saved' ? 'saved' : i.source === 'website' ? 'company website' : 'posting';
    return kind ? `${kind} · ${src}` : src;
  }

  noContactHint(o: FinderOpening): string {
    if (!o.company_id) {
      return 'AI-suggested profiles are not tied to one employer. Open a live listing, or add the employer manually (name + contact) and then use automatic lookup.';
    }
    if (o.enrichment_status === 'none' || o.enrichment_status === 'failed') return o.enrichment_note ?? 'No contact details could be found automatically.';
    return 'No contact details yet. Use “Find details automatically” to read the employer’s website, or add them manually.';
  }

  phoneSource(o: FinderOpening): string {
    return o.contact_phone_source === 'saved' ? 'saved' : o.contact_phone_source === 'website' ? 'company website' : 'posting';
  }

  /** The automatic lookup: official website, its contact/careers pages, AI picks the HR details. Takes 5-20 seconds. */
  enrich(o: FinderOpening): void {
    if (this.enriching() !== null) return;
    this.enriching.set(o.id);
    this.employerError.set(null);
    this.api.enrichEmployer(o.id).subscribe({
      next: (updated) => {
        Object.assign(o, updated);
        this.enriching.set(null);
        this.notice.set(
          updated.enrichment_status === 'found'
            ? `Found contact details for ${updated.company_name} on its website.`
            : updated.enrichment_note ?? 'No contact details could be found automatically.',
        );
      },
      error: (err) => {
        this.enriching.set(null);
        this.notice.set(err?.error?.detail?.message ?? 'The automatic lookup failed. Please try again.');
      },
    });
  }

  toggleStudent(s: EligibleStudent): void {
    if (!this.canPick(s)) return;
    this.selected.has(s.id) ? this.selected.delete(s.id) : this.selected.add(s.id);
  }

  get allPicked(): boolean {
    const pickable = this.filteredStudents.filter((s) => this.canPick(s));
    return pickable.length > 0 && pickable.every((s) => this.selected.has(s.id));
  }

  toggleAll(): void {
    const pickable = this.filteredStudents.filter((s) => this.canPick(s));
    if (this.allPicked) pickable.forEach((s) => this.selected.delete(s.id));
    else pickable.forEach((s) => this.selected.add(s.id));
  }

  setChannel(c: Channel): void {
    this.channel = c;
    if (c === 'email') {
      this.students.filter((s) => !s.has_resume).forEach((s) => this.selected.delete(s.id));
      if (!this.message.trim() && !this.drafting()) this.generateDraft();
    }
  }

  pct(score: number): number {
    return Math.round(score * 100);
  }

  get emailValid(): boolean {
    return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(this.employerEmail.trim());
  }

  get canSubmit(): boolean {
    return !this.submitting() && this.selected.size > 0 && !!this.shareTarget && (this.channel !== 'email' || this.emailValid);
  }

  openListing(url: string): void {
    window.open(this.forceIndiaOnLinkedInSearch(url), '_blank', 'noopener');
  }

  /** LinkedIn job-search links always open scoped to India: if the URL has no
   * `location`, or a different one, it's set to `location=India`. Other URLs
   * (and anything that doesn't parse) are returned unchanged. */
  private forceIndiaOnLinkedInSearch(url: string): string {
    try {
      const u = new URL(url);
      const isLinkedIn = u.hostname === 'linkedin.com' || u.hostname.endsWith('.linkedin.com');
      if (!isLinkedIn || !u.pathname.startsWith('/jobs/search')) return url;
      if (u.searchParams.get('location')?.trim().toLowerCase() === 'india') return url;
      u.searchParams.set('location', 'India');
      return u.toString();
    } catch {
      return url;
    }
  }

  submit(): void {
    if (!this.share || !this.canSubmit) return;
    this.submitting.set(true);
    this.shareError.set(null);
    const job = this.share;
    this.api
      .submit({
        job_id: job.id, job_target: this.shareTarget, student_ids: [...this.selected], channel: this.channel,
        company_id: this.shareEmployerId, employer_email: this.channel === 'email' ? this.employerEmail.trim() : null,
        subject: this.channel === 'email' ? this.subject.trim() || null : null,
        message: this.channel === 'email' ? this.message.trim() || null : null,
      })
      .subscribe({
        next: (sub) => {
          this.submitting.set(false);
          this.share = null;
          const n = `${sub.students.length} student${sub.students.length === 1 ? '' : 's'}`;
          if (sub.email_status === 'failed') {
            this.noticeKind.set('warn');
            this.notice.set(`Saved against ${n}, but the e-mail to ${sub.employer_email} could not be sent (${sub.email_error}). Use “Send again” in Submissions once e-mail is working.`);
          } else {
            this.noticeKind.set('ok');
            this.notice.set(this.channel === 'email' ? `Resumes of ${n} e-mailed to ${sub.employer_email}.` : `Recorded ${n} against ${job.job_title}.`);
          }
          this.loadOpenings();
          this.loadSubmissions();
          this.tab = 'submissions';
        },
        error: (err) => {
          this.submitting.set(false);
          this.shareError.set(err?.error?.detail?.message ?? err?.error?.message ?? 'Could not submit. Please try again.');
        },
      });
  }

  // ------------------------------------------------------------------ submissions
  loadSubmissions(): void {
    this.loadingSubs = true;
    this.api.submissions(this.subProgram, this.subStatus || undefined).subscribe({
      next: (s) => {
        this.submissions = s;
        this.loadingSubs = false;
        s.forEach((sub) => sub.students.forEach((r) => (this.responseDraft[r.id] = r.employer_response ?? '')));
      },
      error: () => (this.loadingSubs = false),
    });
  }

  toggleSub(id: number): void {
    this.openSubs.has(id) ? this.openSubs.delete(id) : this.openSubs.add(id);
  }

  channelLabel(c: string): string {
    return c === 'email' ? 'E-mailed to employer' : c === 'portal' ? 'Applied on job portal' : 'Shared another way';
  }

  count(sub: Submission, status: string): number {
    return sub.students.filter((s) => s.status === status).length;
  }

  summary(sub: Submission): string {
    const parts = STATUS_OPTIONS.map((s) => [s, this.count(sub, s)] as const).filter(([, n]) => n > 0);
    return parts.map(([s, n]) => `${n} ${s}`).join(' · ');
  }

  saveRow(sub: Submission, row: SubmissionStudent, body: { status?: string; employer_response?: string }): void {
    this.savingRow.set(row.id);
    this.api.updateStudent(row.id, body).subscribe({
      next: (updated) => {
        Object.assign(sub, updated);
        updated.students.forEach((r) => (this.responseDraft[r.id] = r.employer_response ?? ''));
        this.savingRow.set(null);
      },
      error: (err) => {
        this.savingRow.set(null);
        this.notice.set(err?.error?.detail?.message ?? 'Could not save the change.');
      },
    });
  }

  onStatus(sub: Submission, row: SubmissionStudent, status: string): void {
    if (status !== row.status) this.saveRow(sub, row, { status });
  }

  onResponseBlur(sub: Submission, row: SubmissionStudent): void {
    const draft = (this.responseDraft[row.id] ?? '').trim();
    if (draft !== (row.employer_response ?? '')) this.saveRow(sub, row, { employer_response: draft });
  }

  /** Sends again an e-mail that failed the first time; the address can be corrected first. */
  resend(sub: Submission): void {
    const address = window.prompt('Send the resumes again to this e-mail address:', sub.employer_email ?? sub.employer_contact_email ?? '');
    if (address === null) return;
    this.resending.set(sub.id);
    this.api.resend(sub.id, address.trim() || undefined).subscribe({
      next: (updated) => {
        Object.assign(sub, updated);
        this.resending.set(null);
        this.noticeKind.set(updated.email_status === 'sent' ? 'ok' : 'warn');
        this.notice.set(updated.email_status === 'sent' ? `E-mail sent to ${updated.employer_email}.` : `Still could not send the e-mail (${updated.email_error}). The record is kept.`);
      },
      error: (err) => {
        this.resending.set(null);
        this.noticeKind.set('warn');
        this.notice.set(err?.error?.detail?.message ?? 'Could not send the e-mail.');
      },
    });
  }

  removeSubmission(sub: Submission): void {
    const mailed = sub.channel === 'email' && sub.email_status === 'sent';
    const text = `Remove this record for ${sub.job_title}?` + (mailed ? ' The e-mail that was already sent cannot be recalled.' : '');
    if (!window.confirm(text)) return;
    this.api.deleteSubmission(sub.id).subscribe(() => {
      this.loadSubmissions();
      this.loadOpenings();
    });
  }
}
