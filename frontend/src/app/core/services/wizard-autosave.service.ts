import { Injectable, signal } from '@angular/core';
import { StudentService } from './student.service';

/** What a student-form step offers so its changes are saved when the student moves to another tab. */
export interface AutosaveOnLeave {
  /** Resolves true when it is fine to leave (saved, or nothing to save), false when the save failed. */
  autosaveOnLeave(): Promise<boolean>;
}

/** Runs a step's own save and reports how it went. The steps' `persist` functions only call back on success, so a
 * validation message or a failed request is recognised by the step no longer being busy while an error is showing. */
export function runAutosave(opts: {
  start: (done: () => void) => void;
  busy: () => boolean;
  failed: () => boolean;
}): Promise<boolean> {
  return new Promise((resolve) => {
    let finished = false;
    const finish = (ok: boolean) => {
      if (!finished) {
        finished = true;
        resolve(ok);
      }
    };
    opts.start(() => finish(true));
    const poll = () => {
      if (finished) return;
      if (!opts.busy()) finish(!opts.failed());
      else setTimeout(poll, 40);
    };
    setTimeout(poll, 40);
  });
}

/** Shared state for "save when switching tabs" on the student form. */
@Injectable({ providedIn: 'root' })
export class WizardAutosaveService {
  /** True while a tab-switch save is running (the step list shows "Saving your changes…"). */
  readonly saving = signal(false);
  /** When the last change was written to the server, so a save made a moment ago (Next / Save Draft) is not repeated. */
  lastWriteAt = 0;
  /** An approved or blocked profile cannot be edited, so there is nothing to save. */
  locked = false;

  constructor(private studentService: StudentService) {}

  refreshLock(): void {
    this.studentService.getMyProfile().subscribe((p) => {
      this.locked = p.approval_status === 'approved';
      this.studentService.getMyRequests().subscribe((r) => (this.locked = this.locked || !!r.blocked));
    });
  }

  noteWrite(): void {
    this.lastWriteAt = Date.now();
  }
}
