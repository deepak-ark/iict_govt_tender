import { Injectable } from '@angular/core';
import { HttpEventType } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import Swal from 'sweetalert2';
import { ResumeService } from './resume.service';

const MAX_BYTES = 10 * 1024 * 1024;
const POLL_INTERVAL_MS = 3000;
const MAX_POLLS = 40; // ~2 minutes before we stop waiting on this tab

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** The whole "upload a CV and my profile fills itself" flow, shared by every
 * screen that offers it. Extraction and the profile write both happen in the
 * Celery worker (see resume_tasks.py) — by the time the status poll reports
 * "ready" the profile is already filled, so there's nothing to review or
 * confirm here, just a modal that stays up until it's done. */
@Injectable({ providedIn: 'root' })
export class ResumeAutofillService {
  constructor(private resumeService: ResumeService) {}

  /** Resolves true once the profile has been filled; false if it couldn't be
   * (the reason has already been shown to the user). */
  async uploadAndAutofill(file: File): Promise<boolean> {
    if (!/\.(pdf|docx)$/i.test(file.name)) {
      return this.fail('Please select a PDF or DOCX resume (.doc must be re-saved as .docx).');
    }
    if (file.size === 0 || file.size > MAX_BYTES) {
      return this.fail('Please select a non-empty resume under 10 MB.');
    }

    Swal.fire({
      title: 'AI is extracting your data',
      html: `
        <p class="autofill-status">Uploading your resume&hellip;</p>
        <div class="autofill-bar"><span class="autofill-fill"></span></div>
        <ol class="autofill-steps">
          <li data-step="1" class="now"><i></i>Upload</li>
          <li data-step="2"><i></i>Read resume</li>
          <li data-step="3"><i></i>Fill profile</li>
        </ol>
        <p class="autofill-note">This usually takes under a minute. Please keep this page open.</p>`,
      width: 480,
      customClass: { popup: 'autofill-popup', title: 'autofill-title', htmlContainer: 'autofill-html' },
      allowOutsideClick: false,
      allowEscapeKey: false,
      showConfirmButton: false,
    });

    try {
      const resumeId = await this.upload(file);
      this.setStep(2, 'Reading your resume and filling in your profile…');
      await this.waitForExtraction(resumeId);
    } catch (err: any) {
      return this.fail(err?.error?.detail?.message ?? err?.message ?? 'Something went wrong while processing your resume.');
    }

    await Swal.fire({
      icon: 'success',
      title: 'Profile updated',
      text: 'Your details were filled in from your resume.',
      timer: 2200,
      timerProgressBar: true,
      showConfirmButton: false,
    });
    return true;
  }

  private upload(file: File): Promise<number> {
    return new Promise((resolve, reject) => {
      this.resumeService.upload(file).subscribe({
        next: (event) => {
          if (event.type === HttpEventType.UploadProgress && event.total) {
            const pct = Math.round((100 * event.loaded) / event.total);
            if (pct >= 100) {
              // The file is up; from here the server and the AI do the work.
              this.setStep(2, 'Reading your resume and filling in your profile…');
            } else {
              this.setStatus(`Uploading your resume… ${pct}%`);
              this.setProgress(pct);
            }
          } else if (event.type === HttpEventType.Response && event.body) {
            resolve(event.body.resume_id);
          }
        },
        error: reject,
      });
    });
  }

  private async waitForExtraction(resumeId: number): Promise<void> {
    for (let attempt = 0; attempt < MAX_POLLS; attempt++) {
      await sleep(POLL_INTERVAL_MS);
      try {
        const res = await firstValueFrom(this.resumeService.getExtractionStatus(resumeId));
        if (res.status === 'ready') return;
      } catch {
        // transient poll failure — keep waiting rather than abandon a job that's still running
      }
    }
    console.warn('Resume extraction not finished — check that the Celery worker and Redis are running.');
    throw new Error(
      'This is taking longer than expected. Your profile will be updated automatically when it finishes, and you\'ll get a notification.',
    );
  }

  private setStatus(text: string): void {
    const el = Swal.getHtmlContainer()?.querySelector('.autofill-status');
    if (el) el.textContent = text;
  }

  /** Width of the progress bar (upload only; the AI steps are indeterminate). */
  private setProgress(pct: number): void {
    const fill = Swal.getHtmlContainer()?.querySelector<HTMLElement>('.autofill-fill');
    if (fill) fill.style.width = `${pct}%`;
  }

  /** Moves the step tracker on: earlier steps done, this one active. Step 2 onwards animates the bar. */
  private setStep(step: number, text: string): void {
    this.setStatus(text);
    const root = Swal.getHtmlContainer();
    root?.querySelectorAll<HTMLElement>('.autofill-steps li').forEach((li) => {
      const n = Number(li.dataset['step']);
      li.classList.toggle('done', n < step);
      li.classList.toggle('now', n === step);
    });
    const bar = root?.querySelector<HTMLElement>('.autofill-bar');
    if (bar) bar.classList.add('busy');
    this.setProgress(100);
  }

  private async fail(message: string): Promise<boolean> {
    await Swal.fire({ icon: 'error', title: 'Could not process your resume', text: message, confirmButtonColor: '#2460ef' });
    return false;
  }
}
