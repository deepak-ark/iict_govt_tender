export interface User {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface ForgotPasswordResponse {
  message: string;
  email_sent: boolean;
  reset_token?: string | null;
  reset_url?: string | null;
}

export interface ResetPasswordResponse {
  message: string;
  success: boolean;
}

export interface VerifyResetTokenResponse {
  valid: boolean;
  email?: string | null;
  message?: string | null;
}


export interface Skill {
  id: number;
  name: string;
  code: string;
  category: string;
}

export interface ProgramRequiredLink {
  link_type: 'linkedin' | 'portfolio' | 'github' | 'youtube' | 'artstation' | 'behance';
  is_required: boolean;
}

export interface Point {
  id: number;
  text: string;
  sort_order: number;
}

export interface OpportunityRole {
  id: number;
  text: string;
  sort_order: number;
}

export interface OpportunityCategory {
  id: number;
  name: string;
  sort_order: number;
  roles: OpportunityRole[];
}

export interface Program {
  id: number;
  name: string;
  code: string;
  duration_label: string | null;
  status: string;
  tagline: string | null;
  short_description: string | null;
  description: string | null;
  cover_image_url: string | null;
  github_url?: string | null;
  youtube_url?: string | null;
  artstation_url?: string | null;
  behance_url?: string | null;
  /** How many batches this programme has, and how many students sit in them. */
  batch_count?: number;
  student_count?: number;
  skills: Skill[];
  required_links: ProgramRequiredLink[];
  objectives: Point[];
  features: Point[];
  usps: Point[];
  enrollment_steps: Point[];
  opportunity_categories: OpportunityCategory[];
}

export interface ProgramCreatePayload {
  name: string;
  code: string;
  duration_label?: string | null;
  tagline?: string | null;
  short_description?: string | null;
  description?: string | null;
  github_url?: string | null;
  youtube_url?: string | null;
  artstation_url?: string | null;
  behance_url?: string | null;
  /** Which links students of this programme must fill in. */
  required_links?: ProgramRequiredLink[];
  /** Soft skills suggested to this programme's students. */
  soft_skills?: string[];
}

export type ProgramUpdatePayload = Partial<ProgramCreatePayload>;

export interface ProgramProject {
  id: number;
  title: string;
  default_tools: string | null;
}

export type BatchStatus = 'active' | 'inactive' | 'archived';

export interface TeacherBrief {
  id: number;
  full_name: string;
  email: string;
}

export interface Batch {
  id: number;
  program_id: number;
  program_name: string;
  name: string;
  code: string;
  year: number;
  start_date: string | null;
  end_date: string | null;
  capacity: number | null;
  status: BatchStatus;
  current_teacher: TeacherBrief | null;
  /** Students enrolled in this batch. */
  student_count?: number;
}

/** One enrolled student in a batch's roster. */
export interface BatchStudent {
  id: number;
  student_code: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  city: string | null;
  approval_status: string;
}

export interface BatchCreatePayload {
  program_id: number;
  name: string;
  code: string;
  year: number;
  start_date?: string | null;
  end_date?: string | null;
  capacity?: number | null;
}

export type BatchUpdatePayload = Partial<Omit<BatchCreatePayload, 'program_id'>>;

export interface TeacherAssignedBatch {
  id: number;
  name: string;
  code: string;
  status: BatchStatus;
  program_id: number;
  program_name: string;
}

export type FacultyType = 'permanent' | 'guest';

export interface Teacher {
  id: number;
  full_name: string;
  email: string;
  employee_code: string | null;
  department: string | null;
  /** Permanent or Guest faculty. */
  faculty_type?: FacultyType;
  assigned_batches: TeacherAssignedBatch[];
}

export type AssignmentAction = 'assigned' | 'reassigned' | 'unassigned';

export interface AssignmentLogEntry {
  id: number;
  batch_id: number;
  batch_name: string;
  program_name: string;
  teacher_id: number | null;
  teacher_name: string | null;
  previous_teacher_id: number | null;
  previous_teacher_name: string | null;
  action: AssignmentAction;
  performed_by_user_id: number;
  performed_by_name: string;
  created_at: string;
}

export type ApprovalStatus = 'draft' | 'submitted' | 'under_review' | 'changes_requested' | 'approved' | 'rejected';

export interface StudentProfile {
  id: number;
  /** The student's login account (Edit Student updates it). */
  user_id?: number | null;
  /** The student's login email (set by the students list). */
  email?: string | null;
  student_code: string;
  program_id: number | null;
  batch_id: number | null;
  first_name: string;
  last_name: string;
  gender: string | null;
  year_of_passing?: number | null;
  passing_month?: number | null;
  city: string | null;
  state: string | null;
  country: string | null;
  phone: string | null;
  professional_email: string | null;
  linkedin_url: string | null;
  linkedin_verified_at?: string | null;
  portfolio_url: string | null;
  github_url: string | null;
  youtube_url: string | null;
  artstation_url: string | null;
  behance_url: string | null;
  professional_summary: string | null;
  profile_photo_asset_id?: number | null;
  approval_status: ApprovalStatus;
}

export interface EducationEntry {
  id?: number;
  qualification: string;
  stream: string | null;
  institution: string | null;
  university_or_board: string | null;
  completion_month: string | null;
  grade: string | null;
}

export interface SkillEntry {
  id?: number;
  skill_id: number | null;
  custom_name: string | null;
  kind: 'software' | 'soft';
  proficiency: 'beginner' | 'intermediate' | 'advanced' | 'expert';
  is_primary: boolean;
  source?: string;
  /** custom_name, or the linked master skill's name (server-computed). */
  name?: string | null;
}

/** One row of the Software & Knowledge Level list as sent to the server. */
export interface SoftwareSkillRow {
  id?: number;
  skill_id?: number | null;
  name: string;
  proficiency: SkillEntry['proficiency'];
}

export interface ProjectEntry {
  id?: number;
  program_project_id: number | null;
  title_override: string | null;
  description: string | null;
  tools: string | null;
  project_url: string | null;
  project_type?: string | null;
  role?: string | null;
  /** The student's title, or the curriculum project's (server-computed). */
  title?: string | null;
  skill_ids?: number[];
}

/** One project card as sent to the server. */
export interface ProjectCard {
  id?: number;
  program_project_id: number | null;
  title: string;
  project_type: string | null;
  role: string | null;
  tools: string | null;
  description: string | null;
  project_url: string | null;
}

export interface ExperienceEntry {
  id?: number;
  title: string;
  organization: string;
  employment_type: string | null;
  start_month: string | null;
  end_month: string | null;
  /** "Currently working here" — shown as Present, no end month. */
  is_current?: boolean;
  description: string | null;
  /** Supporting document (offer / experience letter), uploaded separately. */
  proof_asset_id?: number | null;
  proof_filename?: string | null;
}

export interface CertificationEntry {
  id?: number;
  name: string;
  issuing_organization: string | null;
  credential_id: string | null;
  issue_date: string | null;
  expiry_date: string | null;
  credential_url: string | null;
  proof_asset_id?: number | null;
  proof_filename?: string | null;
}

export interface AwardEntry {
  id?: number;
  title: string;
  issuer: string | null;
  award_date: string | null;
  description: string | null;
  proof_asset_id?: number | null;
  proof_filename?: string | null;
}

export interface PlacementPreference {
  /** Read-only — every role the student can pick (the programme's Career Opportunities). */
  target_job_roles?: string[];
  /** The student's picks; click order = priority. */
  role_priority_1?: string | null;
  role_priority_2?: string | null;
  role_priority_3?: string | null;
  preferred_locations: string | null;
  work_mode: string | null;
  employment_type: string | null;
  expected_salary: string | null;
  willing_to_relocate: boolean;
  notice_period: string | null;
  open_to_internship: boolean;
  open_to_full_time: boolean;
}

export interface ChecklistItem {
  code: string;
  label: string;
  satisfied: boolean;
  /** One line shown under the label. */
  detail?: string | null;
  /** False = informational, never stops a submission. */
  blocking?: boolean;
  /** Worth a look even when satisfied (e.g. only the latest 2 of 3 projects fit the CV). */
  notice?: boolean;
}

export interface SubmissionChecklist {
  ready_to_submit: boolean;
  items: ChecklistItem[];
}

export interface ResumeUploadResponse {
  resume_id: number;
  extraction_status: string;
  celery_task_id: string | null;
}

export interface ResumeTemplate {
  code: string;
  name: string;
  description: string;
}

export interface GeneratedResume {
  id: number;
  kind: 'pdf' | 'website';
  template_code: string;
  created_at: string | null;
  download_url: string | null;
  public_url: string | null;
  /** ATS PDFs: the on-screen HTML version of the same resume (older PDFs have none). */
  preview_url?: string | null;
}

export interface JobOut {
  id: number;
  job_title: string;
  company_name: string | null;
  location: string | null;
  work_mode: string | null;
  employment_type: string | null;
  experience_required: string | null;
  salary_min: number | null;
  salary_max: number | null;
  posted_at: string | null;
  application_url: string;
  description: string | null;
  required_skills: string[];
  preferred_skills: string[];
  created_at: string | null;
  /** 'ai_suggestion' = an opportunity profile suggested by the AI for the student's target role (links to a job-board search). */
  source?: string;
  suggested_role?: string | null;
  typical_employers?: string | null;
}

export interface SuggestionResult {
  generated: number;
  roles: string[];
  skipped_fresh: string[];
  error: string | null;
}

export type ApplicationStatusValue =
  'recommended' | 'viewed' | 'applied' | 'shortlisted' | 'interview' | 'selected' | 'rejected' | 'withdrawn';

export interface MatchedJob {
  job: JobOut;
  match_score: number;
  required_skill_score: number;
  preferred_skill_score: number;
  program_career_score: number;
  application_status: ApplicationStatusValue | null;
  matched_skills?: string[];
  missing_skills?: string[];
  /** 1-3 when the job serves one of the student's prioritised target roles. */
  role_priority?: number | null;
}

/** What Training & Placement did for the student on this job (shown in Application History). */
export interface SharedDetails {
  submission_id: number;
  channel: 'email' | 'portal' | 'manual';
  shared_at: string;
  shared_by: string;
  job_target: string;
  employer_name: string | null;
  employer_website: string | null;
  employer_domain: string | null;
  employer_email: string | null;
  employer_phone: string | null;
  employer_contact_name: string | null;
  employer_response: string | null;
  responded_at: string | null;
  email_status: 'sent' | 'failed' | 'not_applicable';
}

export interface JobApplication {
  id: number;
  job: JobOut;
  status: ApplicationStatusValue;
  applied_at: string | null;
  remarks: string | null;
  updated_at: string | null;
  shared?: SharedDetails | null;
}

export interface JobDashboardSummary {
  recommended_count: number;
  viewed_count: number;
  applied_count: number;
  in_progress_count: number;
  selected_count: number;
  rejected_count: number;
  total_applications: number;
}

export interface JobSource {
  id: number;
  program_id: number;
  label: string;
  url: string;
  is_active: boolean;
  cron_override: string | null;
  last_run_at: string | null;
  consecutive_failure_count: number;
}

export interface ExtractionRun {
  id: number;
  job_source_id: number;
  trigger: 'scheduled' | 'manual' | 'retry';
  status: 'success' | 'partial' | 'failed' | 'running';
  started_at: string;
  finished_at: string | null;
  jobs_extracted: number;
  jobs_new: number;
  jobs_updated: number;
  jobs_failed: number;
  error_message: string | null;
  retry_count: number;
}

export interface SchedulerConfig {
  default_cron: string;
  timezone: string;
}

export interface DeclarationLine {
  id: number;
  text: string;
  sort_order: number;
}

export interface DeclarationAcceptance {
  declaration_line_id: number;
  accepted: boolean;
}

export interface ApprovalItem {
  id: number;
  entity_type: string;
  entity_id: number;
  status: string;
  submitted_at: string;
  reviewed_at?: string | null;
  student_name: string | null;
  student_code?: string | null;
  program_name?: string | null;
  batch_name?: string | null;
  remarks?: string | null;
  email_sent?: boolean | null;
  email_error?: string | null;
  recipient_email?: string | null;
}

export interface SendResumeEmailResponse {
  success: boolean;
  recipient_email?: string | null;
  message: string;
  error?: string | null;
}


export interface ApprovalHistoryEntry {
  id: number;
  from_status: string | null;
  to_status: string;
  comments: string | null;
  actor_id: number;
  created_at: string | null;
}

export interface StudentFullDetail {
  profile: StudentProfile;
  education: EducationEntry[];
  skills: SkillEntry[];
  projects: ProjectEntry[];
  experience: ExperienceEntry[];
  certifications: CertificationEntry[];
  awards: AwardEntry[];
  generated_resumes: GeneratedResume[];
}

export interface StudentDirectoryEntry {
  id: number;
  student_code: string;
  first_name: string;
  last_name: string;
  gender: string | null;
  email: string | null;
  phone: string | null;
  program_name: string | null;
  batch_name: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  linkedin_url: string | null;
  linkedin_verified: boolean;
  portfolio_url: string | null;
  github_url: string | null;
  youtube_url: string | null;
  artstation_url: string | null;
  behance_url: string | null;
  professional_summary: string | null;
  target_job_roles: string[];
  preferred_locations: string | null;
  work_mode: string | null;
  employment_type: string | null;
  expected_salary: string | null;
  willing_to_relocate: boolean;
  notice_period: string | null;
  open_to_internship: boolean;
  open_to_full_time: boolean;
  approval_status: string;
  submitted_at: string | null;
  resume_status: 'Completed' | 'Pending';
  resume_pdf: GeneratedResume | null;
  resume_website: GeneratedResume | null;
}

export interface StudentDirectoryPage {
  items: StudentDirectoryEntry[];
  total: number;
  page: number;
  page_size: number;
  approved_count: number;
  pending_count: number;
}

export interface StudentRequest {
  id: number;
  status: string;
  submitted_at: string;
  reviewed_at: string | null;
  comments: string | null;
}

export interface StudentRequestSummary {
  total_requests: number;
  pending_requests: number;
  approved_requests: number;
  rejected_requests: number;
  /** Faculty-approval attempts allowed, used and left; `blocked` once the last one is declined. */
  max_submissions?: number;
  submissions_used?: number;
  submissions_left?: number;
  blocked?: boolean;
  requests: StudentRequest[];
}

export interface FacultyBatchSummary {
  batch_id: number;
  batch_name: string;
  program_id: number;
  program_name: string;
  student_count: number;
}

export interface FacultyProgramSummary {
  program_id: number;
  program_name: string;
  batch_count: number;
  student_count: number;
}

export interface FacultyDashboard {
  assigned_programs: FacultyProgramSummary[];
  assigned_batches: FacultyBatchSummary[];
  total_students: number;
  pending_submissions: number;
  approved_submissions: number;
  rejected_submissions: number;
}

export interface AdminRequestRow {
  id: number;
  student_id: number;
  student_name: string;
  program_id: number | null;
  program_name: string | null;
  batch_id: number | null;
  batch_name: string | null;
  request_type: string;
  status: string;
  submitted_at: string;
  reviewed_at: string | null;
  assigned_faculty_name: string | null;
  remarks: string | null;
  updated_at: string | null;
}

export interface AdminRequestCountByGroup {
  label: string;
  count: number;
}

export interface AdminRequestSummary {
  total_requests: number;
  pending_requests: number;
  approved_requests: number;
  rejected_requests: number;
  by_program: AdminRequestCountByGroup[];
  by_batch: AdminRequestCountByGroup[];
  by_faculty: AdminRequestCountByGroup[];
}

export interface ManagedUser {
  id: number;
  first_name: string;
  last_name: string;
  email: string;
  phone: string | null;
  role_code: string;
  is_active: boolean;
  created_at: string | null;
  program_id: number | null;
  batch_id: number | null;
  student_code?: string | null;
  /** Faculty accounts only. */
  faculty_type?: FacultyType | null;
}

/** Result of one row of a bulk upload (row 1 of the sheet is the header). */
export interface BulkRowResult {
  row: number;
  ok: boolean;
  message: string;
  detail?: Record<string, string> | null;
}

export interface BulkResult {
  total: number;
  created: number;
  failed: number;
  results: BulkRowResult[];
}

export interface UserUpdatePayload {
  first_name?: string;
  last_name?: string;
  email?: string;
  phone?: string;
  is_active?: boolean;
  /** Students only: move to another programme / batch. */
  program_id?: number | null;
  batch_id?: number | null;
  student_code?: string;
  /** Faculty only. */
  faculty_type?: FacultyType;
}

export interface UserCreatePayload {
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  role_code: string;
  program_id?: number | null;
  batch_id?: number | null;
  /** Students: the Student ID the admin assigns. */
  student_code?: string | null;
  /** Faculty: Permanent or Guest. */
  faculty_type?: FacultyType;
}
