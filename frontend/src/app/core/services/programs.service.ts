import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import {
  DeclarationLine, OpportunityCategory, OpportunityRole, Point, Program,
  BulkResult, ProgramCreatePayload, ProgramProject, ProgramUpdatePayload, Skill,
} from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class ProgramsService {
  private readonly base = `${environment.apiBaseUrl}`;

  constructor(private http: HttpClient) {}

  /** Creates many programs from spreadsheet rows; every row gets its own result. */
  bulkUpload(rows: Record<string, string>[]) {
    return this.http.post<BulkResult>(`${this.base}/programs/bulk`, { rows });
  }

  listPrograms() {
    return this.http.get<Program[]>(`${this.base}/programs`);
  }

  getProgram(id: number) {
    return this.http.get<Program>(`${this.base}/programs/${id}`);
  }

  createProgram(payload: ProgramCreatePayload) {
    return this.http.post<Program>(`${this.base}/programs`, payload);
  }

  updateProgram(id: number, payload: ProgramUpdatePayload) {
    return this.http.patch<Program>(`${this.base}/programs/${id}`, payload);
  }

  publishProgram(id: number) {
    return this.http.post<Program>(`${this.base}/programs/${id}/publish`, {});
  }

  uploadCoverImage(id: number, file: File) {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<Program>(`${this.base}/programs/${id}/cover-image`, form);
  }

  removeCoverImage(id: number) {
    return this.http.delete<Program>(`${this.base}/programs/${id}/cover-image`);
  }

  listProgramProjects(programId: number) {
    return this.http.get<ProgramProject[]>(`${this.base}/programs/${programId}/projects`);
  }

  listSkills() {
    return this.http.get<Skill[]>(`${this.base}/skills`);
  }

  /** The Student Declaration - the same statements for every program. */
  listDeclarations() {
    return this.http.get<DeclarationLine[]>(`${this.base}/programs/declarations`);
  }

  // ---- Program detail-page point sections: same shape for all four,
  // each with its own dynamic add/remove (Objectives, Key Course Features,
  // Why Choose Us / USP, Enrollment Process). ----

  private pointSection(programId: number, section: string) {
    return {
      list: () => this.http.get<Point[]>(`${this.base}/programs/${programId}/${section}`),
      add: (text: string) => this.http.post<Point>(`${this.base}/programs/${programId}/${section}`, { text }),
      remove: (pointId: number) => this.http.delete(`${this.base}/programs/${programId}/${section}/${pointId}`),
    };
  }

  objectives(programId: number) {
    return this.pointSection(programId, 'objectives');
  }

  features(programId: number) {
    return this.pointSection(programId, 'features');
  }

  usps(programId: number) {
    return this.pointSection(programId, 'usps');
  }

  enrollmentSteps(programId: number) {
    return this.pointSection(programId, 'enrollment-steps');
  }

  // ---- Career Opportunities: categories, each with its own dynamic list of roles ----

  listOpportunityCategories(programId: number) {
    return this.http.get<OpportunityCategory[]>(`${this.base}/programs/${programId}/opportunity-categories`);
  }

  addOpportunityCategory(programId: number, name: string) {
    return this.http.post<OpportunityCategory>(`${this.base}/programs/${programId}/opportunity-categories`, { name });
  }

  removeOpportunityCategory(programId: number, categoryId: number) {
    return this.http.delete(`${this.base}/programs/${programId}/opportunity-categories/${categoryId}`);
  }

  addOpportunityRole(categoryId: number, text: string) {
    return this.http.post<OpportunityRole>(`${this.base}/programs/opportunity-categories/${categoryId}/roles`, { text });
  }

  removeOpportunityRole(categoryId: number, roleId: number) {
    return this.http.delete(`${this.base}/programs/opportunity-categories/${categoryId}/roles/${roleId}`);
  }
}
