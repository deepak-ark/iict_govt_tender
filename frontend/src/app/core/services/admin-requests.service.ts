import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { AdminRequestRow, AdminRequestSummary } from '../models/domain.models';

export interface AdminRequestFilters {
  program_id?: number | null;
  batch_id?: number | null;
  student_id?: number | null;
  faculty_id?: number | null;
  status?: string | null;
  q?: string | null;
}

@Injectable({ providedIn: 'root' })
export class AdminRequestsService {
  private readonly base = `${environment.apiBaseUrl}/admin/requests`;

  constructor(private http: HttpClient) {}

  list(filters: AdminRequestFilters = {}) {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== '') params.set(k, String(v));
    });
    const qs = params.toString();
    return this.http.get<AdminRequestRow[]>(`${this.base}${qs ? '?' + qs : ''}`);
  }

  summary() {
    return this.http.get<AdminRequestSummary>(`${this.base}/summary`);
  }
}
