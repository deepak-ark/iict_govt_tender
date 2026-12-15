import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { BulkResult, ManagedUser, UserCreatePayload, UserUpdatePayload } from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class UsersService {
  private readonly base = `${environment.apiBaseUrl}/users`;

  constructor(private http: HttpClient) {}

  list(roleCode?: string) {
    const url = roleCode ? `${this.base}?role_code=${roleCode}` : this.base;
    return this.http.get<ManagedUser[]>(url);
  }

  create(payload: UserCreatePayload) {
    return this.http.post<{ user: ManagedUser; welcome_email_sent: boolean; temporary_password: string }>(this.base, payload);
  }

  /** Creates many students from spreadsheet rows. With `batchId`, they all join that batch and the sheet needs no program/batch columns. */
  bulkUploadStudents(rows: Record<string, string>[], options: { batchId?: number; sendEmails?: boolean } = {}) {
    return this.http.post<BulkResult>(`${this.base}/bulk-students`, {
      rows, batch_id: options.batchId ?? null, send_emails: !!options.sendEmails,
    });
  }

  /** Edit a Student / Faculty / TPA account. Only the fields sent are changed. */
  update(userId: number, payload: UserUpdatePayload) {
    return this.http.patch<ManagedUser>(`${this.base}/${userId}`, payload);
  }

  /** Students list: new temporary password for one student (Admin: any student; Faculty: their own batches). */
  resetStudentPassword(studentId: number) {
    return this.http.post<{ email_sent: boolean; temporary_password: string }>(`${this.base}/students/${studentId}/reset-password`, {});
  }

  resetPassword(userId: number) {
    return this.http.post<{ email_sent: boolean; temporary_password: string }>(`${this.base}/${userId}/reset-password`, {});
  }
}
