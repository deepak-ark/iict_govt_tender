import { inject } from '@angular/core';
import { CanDeactivateFn } from '@angular/router';
import { AutosaveOnLeave, WizardAutosaveService } from '../services/wizard-autosave.service';

/** Moving between student-form tabs saves what was typed in the tab being left. If that save fails (for example a
 * required field is empty) the student stays put with the message shown, instead of losing the change. Navigation
 * to anywhere else (logout, another menu) is never held up. */
export const autosaveGuard: CanDeactivateFn<Partial<AutosaveOnLeave>> = async (component, _route, _state, nextState) => {
  const tabs = inject(WizardAutosaveService);
  const goingToAnotherTab = !!nextState?.url && nextState.url.split('?')[0].startsWith('/wizard/');
  if (!goingToAnotherTab || !component?.autosaveOnLeave || tabs.locked) return true;
  // Next / Save Draft just saved: do not save twice.
  if (Date.now() - tabs.lastWriteAt < 1500) return true;

  tabs.saving.set(true);
  try {
    return await component.autosaveOnLeave();
  } finally {
    tabs.saving.set(false);
  }
};
