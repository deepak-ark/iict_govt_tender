import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { ApprovalHistoryEntry, ApprovalItem, SendResumeEmailResponse, StudentFullDetail } from '../models/domain.models';

@Injectable({ providedIn: 'root' })
export class ApprovalsService {
  private readonly base = `${environment.apiBaseUrl}/approvals`;

  constructor(private http: HttpClient) {}

  listPending() {
    return this.http.get<ApprovalItem[]>(this.base);
  }

  listReviewed() {
    return this.http.get<ApprovalItem[]>(`${this.base}/history`);
  }

  getHistory(approvalId: number) {
    return this.http.get<ApprovalHistoryEntry[]>(`${this.base}/${approvalId}/history`);
  }

  decide(
    approvalId: number,
    decision: 'approved' | 'changes_requested' | 'rejected',
    comments?: string,
    sendEmail: boolean = true,
  ) {
    return this.http.post<ApprovalItem>(`${this.base}/${approvalId}/decide`, {
      decision,
      comments,
      send_email: sendEmail,
    });
  }

  sendResumeEmail(approvalId: number) {
    return this.http.post<SendResumeEmailResponse>(`${this.base}/${approvalId}/send-resume-email`, {});
  }

  getStudentFullDetail(studentId: number) {
    return this.http.get<StudentFullDetail>(`${environment.apiBaseUrl}/students/${studentId}/full`);
  }
}
