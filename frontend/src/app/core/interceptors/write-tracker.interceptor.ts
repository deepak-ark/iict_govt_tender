import { HttpEventType, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { tap } from 'rxjs';
import { WizardAutosaveService } from '../services/wizard-autosave.service';

/** Notes when a student-form change was last written to the server (any non-GET call under /students/me), so the
 * tab-switch autosave can skip a save that has only just happened. */
export const writeTrackerInterceptor: HttpInterceptorFn = (req, next) => {
  const tracker = inject(WizardAutosaveService);
  const isStudentWrite = req.method !== 'GET' && /\/students\/me(\/|$|\?)/.test(req.url);
  return next(req).pipe(tap((event) => {
    if (isStudentWrite && event.type === HttpEventType.Response) tracker.noteWrite();
  }));
};
