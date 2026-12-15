// import { Component, OnInit } from '@angular/core';
// import { CommonModule } from '@angular/common';
// import { StudentService } from '../../../core/services/student.service';
// import { ResumeAutofillService } from '../../../core/services/resume-autofill.service';

// @Component({
//   selector: 'app-wizard-banner',
//   standalone: true,
//   imports: [CommonModule],
//   template: `
//     <div class="upload-banner" *ngIf="loaded">
//       <div class="upload-copy">
//         <span aria-hidden="true" class="bolt"><i class="bi bi-lightning-charge-fill"></i></span>
//         <div>
//           <strong>Student profile &mdash; complete your details below.</strong>
//           <p>Student ID <code>{{ studentCode }}</code></p>
//         </div>
//       </div>
//       <div class="button-row d-flex flex-wrap gap-2">
//         <ng-container *ngIf="!isApproved">
//           <input #resumeInput type="file" accept=".pdf,.docx" hidden (change)="onResumeSelected($event)" />
//           <button type="button" class="btn-common" (click)="resumeInput.click()">Upload CV &amp; Autofill</button>
//         </ng-container>
//       </div>
//     </div>
//   `,
//   styles: [`
//     :host { display: block; }
//     .upload-banner {
//       display: flex; align-items: center; justify-content: space-between; gap: 1rem;
//       background: #f3f6ff; border: 1px solid #dfe6fb; border-radius: 10px;
//       padding: 3px; margin-bottom: 5px;
//     }
//     .upload-copy { display: flex; align-items: center; gap: 0.75rem; }
//     .bolt {
//       display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
//       width: 32px; height: 32px; border-radius: 50%; background: #fdf0d6; color: #b8790a;
//       font-size: 16px;
//     }
//     .upload-copy > div { display: flex; flex-direction: column; gap: 0.15rem; }
//     .upload-copy strong { font-size: 0.95rem; font-weight: 700; color: #2f3ea3; line-height: 1.2; }
//     .upload-copy p { margin: 0; font-size: 0.8rem; color: #6b6483; display: flex; align-items: center; gap: 0.4rem; }
//     .upload-copy code {
//       background: #fde3ee; color: #b3266e; font-size: 0.75rem; font-weight: 600;
//       padding: 0.1rem 0.45rem; border-radius: 5px;
//     }
//     .btn-common {
//       background: #6d28d9; color: #fff; border: 0; border-radius: 4px; padding: 5px 9px;
//       font-weight: 600; font-size: 14px; white-space: nowrap; text-align: center; cursor: pointer;
//     }
//     .btn-common:hover { background: #5b21b6; }
//     @media (max-width: 575px) { .upload-banner { flex-wrap: wrap; } }
//   `],
// })
// export class WizardBannerComponent implements OnInit {
//   loaded = false;
//   studentCode = '';
//   isApproved = false;

//   constructor(private studentService: StudentService, private resumeAutofill: ResumeAutofillService) {}

//   ngOnInit(): void {
//     this.studentService.getMyProfile().subscribe((p) => {
//       this.studentCode = p.student_code;
//       this.isApproved = p.approval_status === 'approved';
//       this.loaded = true;
//     });
//   }

//   async onResumeSelected(event: Event): Promise<void> {
//     const input = event.target as HTMLInputElement;
//     const file = input.files?.[0];
//     input.value = ''; // lets the same file be picked again later
//     if (!file) return;
//     if (await this.resumeAutofill.uploadAndAutofill(file)) window.location.reload();
//   }
// }


import { Component, DestroyRef, OnInit, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { CommonModule } from '@angular/common';
import { NavigationEnd, Router, RouterLink } from '@angular/router';
import { filter } from 'rxjs/operators';
import { ChecklistItem } from '../../../core/models/domain.models';
import { StudentService } from '../../../core/services/student.service';
import { ResumeAutofillService } from '../../../core/services/resume-autofill.service';

/** The strip at the top of every student-form step: the student ID and
 * "Upload CV & Autofill". After a successful autofill the page is reloaded so
 * whichever step is open shows the freshly filled data. */
@Component({
  selector: 'app-wizard-banner',
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
    <div class="blocked-banner" *ngIf="loaded && blocked" role="alert">
      <strong>Your profile is blocked.</strong>
      Both faculty-approval submissions were used without approval, so it can no longer be edited or submitted. 
    </div>
    <div class="resubmit-banner" *ngIf="loaded && isChangesRequested && !blocked" role="alert">
      <strong>Action Required: Resubmit Resume.</strong>
      Faculty reviewed your submission and requested revisions. Please update your details and resubmit on the Student Declaration step.
    </div>
    <div class="upload-banner" *ngIf="loaded">
      <div class="upload-copy">
        <span aria-hidden="true" class="bolt"><i class="bi bi-lightning"></i></span>
        <div>
          <div class="title-row">
            <strong *ngIf="!statusLoaded || pending.length">Student profile &mdash; complete your details below.</strong>
            <strong *ngIf="statusLoaded && !pending.length">Student profile &mdash; all required details are complete.</strong>
            <span class="status-pill complete" *ngIf="statusLoaded && !pending.length">&#10003; Complete</span>
            <span class="status-pill incomplete" *ngIf="statusLoaded && pending.length">
              Incomplete &middot; {{ doneCount }} of {{ totalCount }} done
            </span>
          </div>
          <p>Student ID <code>{{ studentCode }}</code></p>
          <p class="pending-line" *ngIf="statusLoaded && pending.length">
            Pending:
            <ng-container *ngFor="let item of pending; let last = last">
              <a *ngIf="routeFor(item) as link; else plain" [routerLink]="link">{{ item.label }}</a>
              <ng-template #plain><span>{{ item.label }}</span></ng-template>{{ last ? '' : ',' }}
            </ng-container>
          </p>
        </div>
      </div>
      <div class="button-row d-flex flex-wrap gap-2">
        <ng-container *ngIf="!isApproved && !blocked">
          <input #resumeInput type="file" accept=".pdf,.docx" hidden (change)="onResumeSelected($event)" />
          <button type="button" class="btn-common" (click)="resumeInput.click()">Upload CV &amp; Autofill</button>
        </ng-container>
      </div>
    </div>
  `,
  styles: [`
    .blocked-banner { margin-bottom: 8px; padding: 10px 14px; border-radius: 6px; background: #fff0f2; border: 1px solid #f5c2cb; color: #c71944; font-size: 13.5px; }
    .blocked-banner strong { margin-right: 6px; }
    .resubmit-banner { margin-bottom: 8px; padding: 10px 14px; border-radius: 6px; background: #fffbeb; border: 1px solid #fde68a; color: #92400e; font-size: 13.5px; }
    .resubmit-banner strong { margin-right: 6px; }
    :host {
      display: block;
      --brand: #6a2fcf;
      --brand-dark: #5a25b3;
      --ink: #1f1f2e;
      --muted: #6b6b7b;
      font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
    }
    .upload-banner {
      display: flex; align-items: center; justify-content: space-between; gap: 1rem;
      background: #f1eafb; border: 0; border-radius: 12px;
      padding: 1rem 1.5rem; 
      margin: 10px 0 0;
    }
    .upload-copy { display: flex; align-items: center; gap: 1rem; }
    .bolt {
      display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
      width: 44px; height: 44px; border-radius: 10px; background: #fff; color: var(--brand);
      font-size: 20px; box-shadow: 0 1px 2px rgba(31, 31, 46, 0.06);
    }
    .upload-copy > div { display: flex; flex-direction: column; gap: 0.25rem; }
    .upload-copy strong { font-size: 1.05rem; font-weight: 600; color: var(--ink); line-height: 1.25; letter-spacing: -0.01em; }
    .upload-copy p { margin: 0; font-size: 0.82rem; color: var(--muted); display: flex; align-items: center; gap: 0.4rem; }
    .upload-copy code {
      background: transparent; color: var(--brand); font-family: inherit;
      font-size: 0.82rem; font-weight: 600; padding: 0; border-radius: 0;
    }
    .btn-common {
      display: inline-flex; align-items: center; justify-content: center;
      height: 40px; padding: 0 1.1rem;
      background: var(--brand); color: #fff; border: 0; border-radius: 8px;
      font: inherit; font-weight: 600; font-size: 0.82rem; white-space: nowrap; text-align: center; cursor: pointer;
      transition: background 0.15s;
    }
    .btn-common:hover { background: var(--brand-dark); }
    .title-row { display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem 0.75rem; }
    .status-pill {
      display: inline-flex; align-items: center; gap: 0.3rem; padding: 0.15rem 0.6rem; border-radius: 999px;
      font-size: 0.75rem; font-weight: 600; white-space: nowrap;
    }
    .status-pill.complete { background: #dcfce7; color: #166534; border: 1px solid #bbf7d0; }
    .status-pill.incomplete { background: #fef3c7; color: #92400e; border: 1px solid #fde68a; }
    .upload-copy p.pending-line { display: block; color: #92400e; }
    .pending-line a { color: #92400e; font-weight: 600; text-decoration: underline; }
    .pending-line a:hover { color: #78350f; }
    @media (max-width: 575px) { .upload-banner { flex-wrap: wrap; padding: 0.9rem 1rem; } }
  `],
})
export class WizardBannerComponent implements OnInit {
  loaded = false;
  studentCode = '';
  isApproved = false;
  isChangesRequested = false;
  blocked = false;

  /** Required profile sections still to fill (from the submission checklist). */
  pending: ChecklistItem[] = [];
  doneCount = 0;
  totalCount = 0;
  statusLoaded = false;

  /** Checklist items that are about the CV / review rather than the student's own details. */
  private static readonly NOT_DETAILS = new Set(['resume_pdf', 'faculty']);
  /** Which wizard step fixes each required item. */
  private static readonly STEP_FOR: Record<string, string> = {
    personal: '/wizard/personal-info',
    links: '/wizard/contact-links',
    summary: '/wizard/career-summary',
    education: '/wizard/education',
    skills: '/wizard/software-skills',
    projects: '/wizard/projects',
    declarations: '/wizard/declaration',
  };

  private destroyRef = inject(DestroyRef);

  constructor(
    private studentService: StudentService,
    private resumeAutofill: ResumeAutofillService,
    private router: Router,
  ) { }

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => {
      this.studentCode = p.student_code;
      this.isApproved = p.approval_status === 'approved';
      this.isChangesRequested = p.approval_status === 'changes_requested';
      this.loaded = true;
    });
    this.studentService.getMyRequests().subscribe((r) => (this.blocked = !!r.blocked));
    this.loadStatus();
    // Each step autosaves before the route changes, so refresh the status after every move.
    this.router.events
      .pipe(filter((e) => e instanceof NavigationEnd), takeUntilDestroyed(this.destroyRef))
      .subscribe(() => this.loadStatus());
  }

  routeFor(item: ChecklistItem): string | null {
    return WizardBannerComponent.STEP_FOR[item.code] ?? null;
  }

  private loadStatus(): void {
    this.studentService.getChecklist().subscribe({
      next: (checklist) => {
        const required = checklist.items.filter(
          (i) => i.blocking !== false && !WizardBannerComponent.NOT_DETAILS.has(i.code),
        );
        this.pending = required.filter((i) => !i.satisfied);
        this.totalCount = required.length;
        this.doneCount = required.length - this.pending.length;
        this.statusLoaded = true;
      },
      error: () => (this.statusLoaded = false),
    });
  }

  async onResumeSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = ''; // lets the same file be picked again later
    if (!file) return;
    if (await this.resumeAutofill.uploadAndAutofill(file)) window.location.reload();
  }
}
