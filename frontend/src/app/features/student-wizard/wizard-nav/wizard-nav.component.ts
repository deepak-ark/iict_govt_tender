import { Component, Input, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { NavigationEnd, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { filter } from 'rxjs';
import { StudentService } from '../../../core/services/student.service';
import { WizardAutosaveService } from '../../../core/services/wizard-autosave.service';

export interface WizardStep {
  path: string;
  label: string;
}

export const WIZARD_STEPS: WizardStep[] = [
  { path: 'personal-info', label: 'Personal Information' },
  { path: 'contact-links', label: 'Contact & Professional Links' },
  { path: 'career-summary', label: 'Target Job & Summary' },
  { path: 'education', label: 'Educational Qualification' },
  { path: 'software-skills', label: 'Software & Knowledge Level' },
  { path: 'projects', label: 'Projects' },
  { path: 'experience', label: 'Internship / Work Experience' },
  { path: 'certifications', label: 'Certification' },
  { path: 'awards', label: 'Award & Achievements' },
  { path: 'soft-skills', label: 'Professional & Soft Skills' },
  { path: 'declaration', label: 'Student Declaration' },
];

@Component({
  selector: 'app-wizard-nav',
  standalone: true,
  imports: [CommonModule, RouterLink, RouterLinkActive],
  template: `
    <aside aria-label="Student form steps" class="student-form-left">
      <!-- <p class="locked-banner" *ngIf="isApproved">
        Your profile has been approved by faculty and is now locked — details below can no longer be edited.
      </p> -->
      <ol class="steps">
        <li *ngFor="let step of steps; let i = index">
          <a class="step" [class.active]="step.path === activeStep" routerLink="/wizard/{{ step.path }}">
            <span class="step-number">{{ i + 1 }}</span>
            <span>{{ step.label }}</span>
          </a>
        </li>
      </ol>
    </aside>
  `,
})
export class WizardNavComponent implements OnInit {
  @Input() activeStep = '';
  steps = WIZARD_STEPS;
  isApproved = false;

  constructor(private studentService: StudentService, private router: Router, public tabs: WizardAutosaveService) {
    // The nav now lives in the wizard frame and is not rebuilt per step, so it follows the URL itself.
    this.router.events.pipe(filter((e) => e instanceof NavigationEnd)).subscribe(() => this.syncFromUrl());
    this.syncFromUrl();
  }

  private syncFromUrl(): void {
    const step = this.steps.find((x) => this.router.url.split('?')[0].split('#')[0].endsWith('/' + x.path));
    if (step) this.activeStep = step.path;
  }

  ngOnInit(): void {
    this.studentService.getMyProfile().subscribe((p) => (this.isApproved = p.approval_status === 'approved'));
  }
}
