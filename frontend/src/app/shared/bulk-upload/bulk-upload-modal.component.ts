import { Component, EventEmitter, Input, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Observable } from 'rxjs';
import { ExcelService } from '../../core/services/excel.service';
import { BulkResult, BulkRowResult } from '../../core/models/domain.models';

export type { BulkResult, BulkRowResult };

/** One column of the upload sheet. `key` is the field name the server expects. */
export interface BulkField {
  header: string;
  key: string;
  required?: boolean;
  sample: string;
  /** Other header spellings accepted in the uploaded file. */
  aliases?: string[];
}

const MAX_ROWS = 500;
const norm = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, '');

/** Bulk-upload popup used for programs, batches and students: download the Excel template, pick a
 * filled-in file, review it, upload — then see what was created and exactly which rows failed and why. */
@Component({
  selector: 'app-bulk-upload-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './bulk-upload-modal.component.html',
  styleUrl: './bulk-upload-modal.component.scss',
})
export class BulkUploadModalComponent {
  @Input({ required: true }) title = '';
  /** What a row is, e.g. "program", used in messages and file names. */
  @Input({ required: true }) noun = '';
  @Input({ required: true }) fields: BulkField[] = [];
  @Input({ required: true }) send!: (rows: Record<string, string>[], options: { sendEmails: boolean }) => Observable<BulkResult>;
  @Input() note = '';
  /** Students: lets the admin choose whether welcome emails go out. */
  @Input() emailOption = false;
  /** Students: the result includes temporary passwords, offered as an Excel download. */
  @Input() credentials = false;
  /** Existing item names to validate against before upload (e.g. program names). */
  @Input() existingNames: string[] = [];
  /** Existing item codes to validate against before upload (e.g. program codes). */
  @Input() existingCodes: string[] = [];
  @Output() done = new EventEmitter<void>();
  @Output() closed = new EventEmitter<void>();

  step = signal<'pick' | 'review' | 'result'>('pick');
  fileName = '';
  rows: Record<string, string>[] = [];
  problem = signal<string | null>(null);
  uploading = signal(false);
  sendEmails = false;
  result: BulkResult | null = null;

  constructor(private excel: ExcelService) {}

  get headers(): string[] {
    return this.fields.map((f) => f.header + (f.required ? ' *' : ''));
  }

  get failures(): BulkRowResult[] {
    return this.result?.results.filter((r) => !r.ok) ?? [];
  }

  close(): void {
    if (this.uploading()) return;
    if (this.result && this.result.created > 0) this.done.emit();
    this.closed.emit();
  }

  downloadTemplate(): void {
    void this.excel.download(`${this.noun}-upload-template`, this.headers, [this.fields.map((f) => f.sample)]);
  }

  async onFile(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    this.problem.set(null);
    if (!/\.xlsx$/i.test(file.name)) {
      this.problem.set('Please choose an Excel file saved as .xlsx (use the template for the right layout).');
      return;
    }
    try {
      const sheet = await this.excel.read(file);
      const header = sheet[0] ?? [];
      const column = new Map<string, number>();
      header.forEach((h, i) => column.set(norm(h), i));

      const index: Record<string, number> = {};
      const missing: string[] = [];
      for (const f of this.fields) {
        const at = [f.header, f.key, ...(f.aliases ?? [])].map(norm).find((n) => column.has(n));
        if (at !== undefined) index[f.key] = column.get(at)!;
        else if (f.required) missing.push(f.header);
      }
      if (missing.length) {
        this.problem.set(`The file is missing the column${missing.length > 1 ? 's' : ''}: ${missing.join(', ')}. Download the template to see the layout.`);
        return;
      }

      // Remember each line's spreadsheet row number (`_row`) so error messages point at the right row.
      const rows: Record<string, string>[] = [];
      sheet.slice(1).forEach((cells, i) => {
        const row: Record<string, string> = {};
        for (const f of this.fields) row[f.key] = index[f.key] === undefined ? '' : (cells[index[f.key]] ?? '');
        if (Object.values(row).some((v) => v !== '')) rows.push({ ...row, _row: String(i + 2) });
      });
      if (!rows.length) {
        this.problem.set('The file has no data rows under the header.');
        return;
      }
      if (rows.length > MAX_ROWS) {
        this.problem.set(`That file has ${rows.length} rows — please upload at most ${MAX_ROWS} at a time.`);
        return;
      }

      // Check for duplicate names/codes within the file or matching existing items
      const nameKey = this.fields.find((f) => f.key === 'name')?.key;
      const codeKey = this.fields.find((f) => f.key === 'code')?.key;

      if (nameKey) {
        const seenNames = new Map<string, string>();
        for (const r of rows) {
          const val = (r[nameKey] ?? '').trim().toLowerCase();
          if (val) {
            if (seenNames.has(val)) {
              this.problem.set(`The file contains duplicate ${this.noun} name "${(r[nameKey] ?? '').trim()}" (rows ${seenNames.get(val)} and ${r['_row']}). Each ${this.noun} must have a unique name.`);
              return;
            }
            seenNames.set(val, r['_row']);
          }
        }

        if (this.existingNames && this.existingNames.length) {
          const existingSet = new Set(this.existingNames.map((n) => n.trim().toLowerCase()));
          for (const r of rows) {
            const rawVal = (r[nameKey] ?? '').trim();
            if (rawVal && existingSet.has(rawVal.toLowerCase())) {
              this.problem.set(`A ${this.noun} with name "${rawVal}" already exists (row ${r['_row']}).`);
              return;
            }
          }
        }
      }

      if (codeKey) {
        const seenCodes = new Map<string, string>();
        for (const r of rows) {
          const val = (r[codeKey] ?? '').trim().toLowerCase();
          if (val) {
            if (seenCodes.has(val)) {
              this.problem.set(`The file contains duplicate ${this.noun} code "${(r[codeKey] ?? '').trim()}" (rows ${seenCodes.get(val)} and ${r['_row']}).`);
              return;
            }
            seenCodes.set(val, r['_row']);
          }
        }

        if (this.existingCodes && this.existingCodes.length) {
          const existingCodeSet = new Set(this.existingCodes.map((c) => c.trim().toLowerCase()));
          for (const r of rows) {
            const rawName = nameKey ? (r[nameKey] ?? '').trim() : '';
            const rawCode = (r[codeKey] ?? '').trim();
            if (rawName && rawCode && existingCodeSet.has(rawCode.toLowerCase())) {
              this.problem.set(`A ${this.noun} with code "${rawCode}" already exists (row ${r['_row']}).`);
              return;
            }
          }
        }
      }

      this.fileName = file.name;
      this.rows = rows;
      this.step.set('review');
    } catch {
      this.problem.set('That file could not be read. Make sure it is a valid .xlsx file.');
    }
  }

  upload(): void {
    this.uploading.set(true);
    this.problem.set(null);
    this.send(this.rows, { sendEmails: this.sendEmails }).subscribe({
      next: (res) => {
        this.uploading.set(false);
        this.result = res;
        this.step.set('result');
        if (res.created > 0) this.done.emit();
      },
      error: (err) => {
        this.uploading.set(false);
        const detail = err?.error?.detail;
        const msg = typeof detail === 'string' ? detail : (detail?.message ?? err?.error?.message ?? (typeof err?.error === 'string' ? err.error : err?.message));
        this.problem.set(msg || 'The upload failed. Please try again.');
      },
    });
  }

  again(): void {
    this.rows = [];
    this.result = null;
    this.fileName = '';
    this.problem.set(null);
    this.step.set('pick');
  }

  downloadCredentials(): void {
    const ok = this.result?.results.filter((r) => r.ok && r.detail) ?? [];
    void this.excel.download('student-credentials', ['Row', 'Student ID', 'Email', 'Temporary password', 'Welcome email sent'],
      ok.map((r) => [r.row, r.detail!['student_id'] ?? '', r.detail!['email'] ?? '', r.detail!['temporary_password'] ?? '', r.detail!['welcome_email_sent'] ?? 'not requested']));
  }

  downloadErrors(): void {
    void this.excel.download(`${this.noun}-upload-errors`, ['Row', 'Problem'], this.failures.map((f) => [f.row, f.message]));
  }
}
