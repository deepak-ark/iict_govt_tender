import { Injectable } from '@angular/core';
import writeXlsxFile from 'write-excel-file/browser';
import { readSheet } from 'read-excel-file/browser';

export type ExcelCell = string | number | boolean | Date | null | undefined;

/** Reads and writes real `.xlsx` files in the browser (grid export, bulk-upload templates and reports). */
@Injectable({ providedIn: 'root' })
export class ExcelService {
  /** Saves `headers` + `rows` as an Excel file with a bold header row and sensible column widths. */
  async download(fileName: string, headers: string[], rows: ExcelCell[][]): Promise<void> {
    const cell = (v: ExcelCell) => (v === null || v === undefined || v === '' ? null : v instanceof Date || typeof v === 'number' || typeof v === 'boolean' ? v : String(v));
    const data = [
      headers.map((h) => ({ value: h, fontWeight: 'bold' as const })),
      ...rows.map((r) => r.map(cell)),
    ];
    const widths = headers.map((h, i) => {
      const longest = Math.max(h.length, ...rows.slice(0, 200).map((r) => String(r[i] ?? '').length));
      return { width: Math.min(60, Math.max(10, longest + 2)) };
    });
    await writeXlsxFile(data as never, { columns: widths }).toFile(fileName.endsWith('.xlsx') ? fileName : `${fileName}.xlsx`);
  }

  /** The first sheet of an `.xlsx` file as rows of trimmed strings (dates as YYYY-MM-DD). The first row is the header. */
  async read(file: File): Promise<string[][]> {
    const sheet = await readSheet(file);
    return (sheet as unknown[][]).map((row) =>
      row.map((value) => {
        if (value === null || value === undefined) return '';
        if (value instanceof Date) return value.toISOString().slice(0, 10);
        return String(value).trim();
      }),
    );
  }
}
