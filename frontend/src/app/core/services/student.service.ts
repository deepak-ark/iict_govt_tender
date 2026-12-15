import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { map } from 'rxjs/operators';
import { environment } from '../../../environments/environment';
import {
  AwardEntry, CertificationEntry, DeclarationAcceptance, EducationEntry, ExperienceEntry, PlacementPreference,
  ProjectCard, ProjectEntry, SkillEntry, SoftwareSkillRow, StudentDirectoryEntry, StudentDirectoryPage, StudentProfile,
  StudentRequestSummary, SubmissionChecklist,
} from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class StudentService {
  private readonly base = `${environment.apiBaseUrl}/students`;

  constructor(private http: HttpClient) {}

  getMyProfile() {
    return this.http.get<StudentProfile>(`${this.base}/me`);
  }

  updateMyProfile(patch: Partial<StudentProfile>) {
    return this.http.patch<StudentProfile>(`${this.base}/me`, patch);
  }

  /** Two or three sample summaries written around the given job targets (nothing is saved). */
  summarySamples(jobTargets: string[]) {
    return this.http.post<{ samples: { style: string; text: string }[]; targets: string[]; ai: boolean }>(
      `${this.base}/me/professional-summary/samples`, { job_targets: jobTargets });
  }

  generateProfessionalSummary(jobTargets: string[]) {
    return this.http.post<{ summary: string }>(`${this.base}/me/professional-summary/generate`, { job_targets: jobTargets });
  }

  uploadProfilePhoto(file: File) {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<StudentProfile>(`${this.base}/me/photo`, form);
  }

  getProfilePhoto() {
    return this.http.get(`${this.base}/me/photo`, { responseType: 'blob' });
  }

  // Education
  listEducation() { return this.http.get<EducationEntry[]>(`${this.base}/me/education`); }
  addEducation(entry: EducationEntry) { return this.http.post<EducationEntry>(`${this.base}/me/education`, entry); }
  /** Saves every education card in order (first = latest); omitted saved entries are deleted. */
  saveEducation(items: EducationEntry[]) { return this.http.put<EducationEntry[]>(`${this.base}/me/education`, { items }); }
  removeEducation(id: number) { return this.http.delete(`${this.base}/me/education/${id}`); }

  // Professional profile
  upsertProfessionalProfile(payload: Record<string, any>) {
    return this.http.put(`${this.base}/me/professional-profile`, payload);
  }

  // Skills (software + soft)
  listSkills() { return this.http.get<SkillEntry[]>(`${this.base}/me/skills`); }
  addSkill(entry: SkillEntry) { return this.http.post<SkillEntry>(`${this.base}/me/skills`, entry); }
  /** Saves the whole software list; saved rows missing from it are deleted. */
  saveSoftwareSkills(items: SoftwareSkillRow[]) { return this.http.put<SkillEntry[]>(`${this.base}/me/skills/software`, { items }); }
  /** Saves the whole soft-skills list; saved soft skills missing from it are deleted. */
  saveSoftSkills(items: SoftwareSkillRow[]) { return this.http.put<SkillEntry[]>(`${this.base}/me/skills/soft`, { items }); }
  removeSkill(id: number) { return this.http.delete(`${this.base}/me/skills/${id}`); }

  // Projects
  listProjects() { return this.http.get<ProjectEntry[]>(`${this.base}/me/projects`); }
  addProject(entry: ProjectEntry) { return this.http.post<ProjectEntry>(`${this.base}/me/projects`, entry); }
  /** Saves every project card, latest first; saved projects missing from the list are deleted. */
  saveProjects(items: ProjectCard[]) { return this.http.put<ProjectEntry[]>(`${this.base}/me/projects`, { items }); }
  removeProject(id: number) { return this.http.delete(`${this.base}/me/projects/${id}`); }

  // Experience
  listExperience() { return this.http.get<ExperienceEntry[]>(`${this.base}/me/experience`); }
  /** Saves every experience card; saved entries missing from the list are deleted. */
  saveExperience(items: ExperienceEntry[]) { return this.http.put<ExperienceEntry[]>(`${this.base}/me/experience`, { items }); }
  addExperience(entry: ExperienceEntry) { return this.http.post<ExperienceEntry>(`${this.base}/me/experience`, entry); }
  uploadExperienceProof(experienceId: number, file: File) {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<ExperienceEntry>(`${this.base}/me/experience/${experienceId}/proof`, form);
  }
  getExperienceProof(experienceId: number) {
    return this.http.get(`${this.base}/me/experience/${experienceId}/proof`, { responseType: 'blob' });
  }

  // Certifications
  listCertifications() { return this.http.get<CertificationEntry[]>(`${this.base}/me/certifications`); }
  /** Saves every certification card; saved ones missing from the list are deleted. Proof files upload separately. */
  saveCertifications(items: CertificationEntry[]) { return this.http.put<CertificationEntry[]>(`${this.base}/me/certifications`, { items }); }
  addCertification(entry: CertificationEntry) { return this.http.post<CertificationEntry>(`${this.base}/me/certifications`, entry); }
  uploadCertificationProof(certificationId: number, file: File) {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<CertificationEntry>(`${this.base}/me/certifications/${certificationId}/proof`, form);
  }
  /** Proof files are served from an authenticated endpoint (not /media), so
   * viewing them means fetching a blob through HttpClient (which carries the
   * auth header via the interceptor) rather than a plain <a href>. */
  getCertificationProof(certificationId: number) {
    return this.http.get(`${this.base}/me/certifications/${certificationId}/proof`, { responseType: 'blob' });
  }

  // Awards
  listAwards() { return this.http.get<AwardEntry[]>(`${this.base}/me/awards`); }
  /** Saves every award card; saved ones missing from the list are deleted. Proof files upload separately. */
  saveAwards(items: AwardEntry[]) { return this.http.put<AwardEntry[]>(`${this.base}/me/awards`, { items }); }
  addAward(entry: AwardEntry) { return this.http.post<AwardEntry>(`${this.base}/me/awards`, entry); }
  uploadAwardProof(awardId: number, file: File) {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<AwardEntry>(`${this.base}/me/awards/${awardId}/proof`, form);
  }
  getAwardProof(awardId: number) {
    return this.http.get(`${this.base}/me/awards/${awardId}/proof`, { responseType: 'blob' });
  }

  // Placement preference (target job roles)
  getPlacementPreference() { return this.http.get<PlacementPreference>(`${this.base}/me/placement-preference`); }
  setPlacementPreference(payload: PlacementPreference) { return this.http.put<PlacementPreference>(`${this.base}/me/placement-preference`, payload); }

  // Declarations
  listDeclarationAcceptances() {
    return this.http.get<DeclarationAcceptance[]>(`${this.base}/me/declarations`);
  }
  acceptDeclaration(declarationLineId: number, accepted: boolean) {
    return this.http.post(`${this.base}/me/declarations/accept`, { declaration_line_id: declarationLineId, accepted });
  }

  // Checklist + submit
  getChecklist() { return this.http.get<SubmissionChecklist>(`${this.base}/me/checklist`); }
  submit() { return this.http.post<StudentProfile>(`${this.base}/me/submit`, {}); }
  getMyRequests() { return this.http.get<StudentRequestSummary>(`${this.base}/me/requests`); }

  // Teacher-scoped listing
  listStudents(params: { batch_id?: number; program_id?: number } = {}) {
    const qs = new URLSearchParams(params as any).toString();
    return this.http.get<StudentProfile[]>(`${this.base}${qs ? '?' + qs : ''}`);
  }

  /** Placement-facing directory (submitted/under_review/approved only),
   * pre-joined with program/batch names, target job roles, and each
   * student's latest generated PDF/website — backs the "Approved Student
   * Resumes & Portfolios" page. Pagination and q (name/email/phone) are
   * applied on the server. */
  getDirectory(params: { page?: number; page_size?: number; q?: string; all?: boolean } = {}) {
    let httpParams = new HttpParams();
    if (params.page != null) httpParams = httpParams.set('page', String(params.page));
    if (params.page_size != null) httpParams = httpParams.set('page_size', String(params.page_size));
    if (params.q?.trim()) httpParams = httpParams.set('q', params.q.trim());
    if (params.all) httpParams = httpParams.set('all', 'true');
    return this.http.get<StudentDirectoryPage | StudentDirectoryEntry[]>(`${this.base}/directory`, { params: httpParams }).pipe(
      map((res) => this.normalizeDirectoryPage(res, params)),
    );
  }

  private normalizeDirectoryPage(
    res: StudentDirectoryPage | StudentDirectoryEntry[],
    params: { page?: number; page_size?: number; q?: string; all?: boolean },
  ): StudentDirectoryPage {
    if (!Array.isArray(res)) {
      return { ...res, items: res.items ?? [] };
    }
    const q = (params.q ?? '').trim().toLowerCase();
    const filtered = q
      ? res.filter((s) => {
          const name = `${s.first_name ?? ''} ${s.last_name ?? ''}`.toLowerCase();
          return name.includes(q)
            || (s.email ?? '').toLowerCase().includes(q)
            || (s.phone ?? '').toLowerCase().includes(q);
        })
      : res;
    const page = params.page ?? 1;
    const pageSize = params.page_size ?? 20;
    const items = params.all ? filtered : filtered.slice((page - 1) * pageSize, page * pageSize);
    return {
      items,
      total: filtered.length,
      page,
      page_size: pageSize,
      approved_count: res.filter((s) => s.approval_status === 'approved').length,
      pending_count: res.filter((s) => s.approval_status === 'submitted' || s.approval_status === 'under_review').length,
    };
  }
}
