import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { FacultyDashboard } from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class FacultyService {
  private readonly base = `${environment.apiBaseUrl}/faculty`;

  constructor(private http: HttpClient) {}

  getDashboard() {
    return this.http.get<FacultyDashboard>(`${this.base}/dashboard`);
  }
}
