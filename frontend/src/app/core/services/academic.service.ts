import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import {
  AssignmentLogEntry, Batch, BatchCreatePayload, BulkResult, BatchStudent, BatchStatus, BatchUpdatePayload, Teacher,
} from '../models/domain.models';

/** Admin module: Program → Batch → Teacher Assignment. Batch shape and the
 * assign/reassign/unassign endpoints mirror app/api/v1/academic.py exactly —
 * see that file for the one-teacher-per-batch enforcement this is a client for. */
@Injectable({ providedIn: 'root' })
export class AcademicService {
  private readonly base = `${environment.apiBaseUrl}`;

  constructor(private http: HttpClient) {}

  // ---- Batch Management ----

  listBatches(params: { programId?: number; status?: BatchStatus } = {}) {
    const query = new URLSearchParams();
    if (params.programId) query.set('program_id', String(params.programId));
    if (params.status) query.set('status', params.status);
    const qs = query.toString();
    return this.http.get<Batch[]>(`${this.base}/batches${qs ? '?' + qs : ''}`);
  }

  getBatch(id: number) {
    return this.http.get<Batch>(`${this.base}/batches/${id}`);
  }

  /** Everyone enrolled in a batch — Program → Batch → Students. */
  listBatchStudents(batchId: number) {
    return this.http.get<BatchStudent[]>(`${this.base}/batches/${batchId}/students`);
  }

  bulkUploadBatches(rows: Record<string, string>[]) {
    return this.http.post<BulkResult>(`${this.base}/batches/bulk`, { rows });
  }

  /** Assigns teachers to batches from spreadsheet rows (teacher email + program + batch). */
  bulkAssignTeachers(rows: Record<string, string>[]) {
    return this.http.post<BulkResult>(`${this.base}/batch-assignments/bulk`, { rows });
  }

  createBatch(payload: BatchCreatePayload) {
    return this.http.post<Batch>(`${this.base}/batches`, payload);
  }

  updateBatch(id: number, payload: BatchUpdatePayload) {
    return this.http.patch<Batch>(`${this.base}/batches/${id}`, payload);
  }

  setBatchStatus(id: number, status: BatchStatus) {
    return this.http.patch<Batch>(`${this.base}/batches/${id}`, { status });
  }

  // ---- Teachers ----

  listTeachers() {
    return this.http.get<Teacher[]>(`${this.base}/teachers`);
  }

  // ---- Teacher Assignment ----

  assignBatch(teacherId: number, batchId: number) {
    return this.http.post<Batch>(`${this.base}/batch-assignments`, { teacher_id: teacherId, batch_id: batchId });
  }

  reassignBatch(batchId: number, newTeacherId: number) {
    return this.http.post<Batch>(`${this.base}/batch-assignments/reassign`, { batch_id: batchId, new_teacher_id: newTeacherId });
  }

  unassignBatch(batchId: number) {
    return this.http.delete<Batch>(`${this.base}/batch-assignments/${batchId}`);
  }

  listAssignmentLog(params: { batchId?: number; teacherId?: number } = {}) {
    const query = new URLSearchParams();
    if (params.batchId) query.set('batch_id', String(params.batchId));
    if (params.teacherId) query.set('teacher_id', String(params.teacherId));
    const qs = query.toString();
    return this.http.get<AssignmentLogEntry[]>(`${this.base}/batch-assignments/log${qs ? '?' + qs : ''}`);
  }
}
