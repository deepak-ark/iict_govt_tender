import { Injectable } from '@angular/core';
import { HttpClient, HttpEvent } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { GeneratedResume, ResumeTemplate, ResumeUploadResponse } from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class ResumeService {
  private readonly base = `${environment.apiBaseUrl}/resumes`;

  constructor(private http: HttpClient) {}

  /** Reports real browser upload progress (HttpEventType.UploadProgress) so
   * the UI can show an actual percentage instead of an indeterminate spinner
   * while the file itself is transferring. */
  upload(file: File): Observable<HttpEvent<ResumeUploadResponse>> {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<ResumeUploadResponse>(`${this.base}/upload`, form, {
      reportProgress: true,
      observe: 'events',
    });
  }

  list() {
    return this.http.get<any[]>(`${this.base}`);
  }

  getExtractionStatus(resumeId: number) {
    return this.http.get<{ status: 'pending' | 'ready'; extraction_id?: number; review_status?: string }>(
      `${this.base}/${resumeId}/extraction-status`,
    );
  }

  // ---- Generated resume (ATS PDF + one-page website) ----

  listTemplates() {
    return this.http.get<ResumeTemplate[]>(`${this.base}/templates`);
  }

  /** Public, unauthenticated HTML endpoint rendering a fixed sample profile
   * through the real template — embedded directly as an iframe src so a
   * student can see the format before generating their own. */
  sampleTemplateUrl(templateCode: string) {
    return `${this.base}/templates/${templateCode}/sample?view=paper`;
  }

  listGenerated() {
    return this.http.get<GeneratedResume[]>(`${this.base}/generated`);
  }

  generatePdf(templateCode: string) {
    return this.http.post<GeneratedResume>(`${this.base}/generate/pdf`, { template_code: templateCode });
  }

  generateWebsite(templateCode: string) {
    return this.http.post<GeneratedResume>(`${this.base}/generate/website`, { template_code: templateCode });
  }

  /** Generated-resume download (PDF or website HTML) is served from an
   * authenticated endpoint, so it goes through HttpClient (carries the auth
   * header) as a blob rather than a plain <a href>, same pattern as
   * certification/award proof files. The backend forces a real download via
   * Content-Disposition: attachment regardless of kind. */
  /** The HTML twin of a generated ATS PDF, as text, for the review popup. */
  getPreviewHtml(previewUrl: string) {
    return this.http.get(`${environment.apiBaseUrl}${previewUrl}`, { responseType: 'text' });
  }

  downloadGenerated(generatedId: number) {
    return this.http.get(`${this.base}/generated/${generatedId}/download`, { responseType: 'blob' });
  }

  /** Same download, addressed by the server-provided `download_url` path
   * instead of an id — used by the faculty review screen, whose
   * reviewer-scoped route (/resumes/students/{id}/generated/{id}/download)
   * differs from the student's own. */
  downloadByUrl(downloadUrl: string) {
    return this.http.get(`${environment.apiBaseUrl}${downloadUrl}`, { responseType: 'blob' });
  }

  /** Same path as downloadByUrl, but as a plain string — for cells in an
   * exported sheet, not a fetch. Still an authenticated app route (needs
   * sign-in to actually open), unlike a website's public_url. */
  absoluteDownloadUrl(downloadUrl: string) {
    return `${environment.apiBaseUrl}${downloadUrl}`;
  }

  /** The website deliverable is saved under the public /media mount, so its
   * public_url (e.g. "/media/resume-sites/1/xyz.html") needs the backend
   * origin — not the /api/v1-prefixed apiBaseUrl — prepended. */
  publicWebsiteUrl(publicUrl: string) {
    return `${environment.apiOrigin}${publicUrl}`;
  }
}
