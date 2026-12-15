import { DATE_PIPE_DEFAULT_OPTIONS } from '@angular/common';
import { ApplicationConfig, provideZoneChangeDetection } from '@angular/core';
import { provideRouter } from '@angular/router';
import { provideHttpClient, withInterceptors } from '@angular/common/http';

import { routes } from './app.routes';
import { authInterceptor } from './core/interceptors/auth.interceptor';
import { writeTrackerInterceptor } from './core/interceptors/write-tracker.interceptor';
import { IST_OFFSET } from './core/utils/ist';

export const appConfig: ApplicationConfig = {
  providers: [
    provideZoneChangeDetection({ eventCoalescing: true }),
    provideRouter(routes),
    // Every `| date` in the app renders in India Standard Time, whatever the browser's own zone is.
    { provide: DATE_PIPE_DEFAULT_OPTIONS, useValue: { timezone: IST_OFFSET } },
    provideHttpClient(withInterceptors([authInterceptor, writeTrackerInterceptor])),
  ],
};
