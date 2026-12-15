import { Routes } from '@angular/router';
import { PortalLayoutComponent } from './layout/portal-layout/portal-layout.component';
import { LoginComponent } from './features/auth/login/login.component';
import { ForgotPasswordComponent } from './features/auth/forgot-password/forgot-password.component';
import { ResetPasswordComponent } from './features/auth/reset-password/reset-password.component';
import { HomeRedirectComponent } from './features/home/home-redirect.component';
import { authGuard } from './core/guards/auth.guard';
import { roleGuard } from './core/guards/role.guard';
import { menuGuard } from './core/guards/menu.guard';
import { autosaveGuard } from './core/guards/autosave.guard';

import { WizardShellComponent } from './features/student-wizard/wizard-shell/wizard-shell.component';
import { PersonalInfoComponent } from './features/student-wizard/personal-info/personal-info.component';
import { ContactLinksComponent } from './features/student-wizard/contact-links/contact-links.component';
import { CareerSummaryComponent } from './features/student-wizard/career-summary/career-summary.component';
import { EducationComponent } from './features/student-wizard/education/education.component';
import { SoftwareSkillsComponent } from './features/student-wizard/software-skills/software-skills.component';
import { ProjectsComponent } from './features/student-wizard/projects/projects.component';
import { ExperienceComponent } from './features/student-wizard/experience/experience.component';
import { CertificationsComponent } from './features/student-wizard/certifications/certifications.component';
import { AwardsComponent } from './features/student-wizard/awards/awards.component';
import { SoftSkillsComponent } from './features/student-wizard/soft-skills/soft-skills.component';
import { DeclarationComponent } from './features/student-wizard/declaration/declaration.component';

import { ResumePreviewComponent } from './features/resume/resume-preview/resume-preview.component';
import { OpportunitiesComponent } from './features/opportunities/opportunities.component';
import { ApplicationHistoryComponent } from './features/application-history/application-history.component';
import { CvRecordsComponent } from './features/cv-records/cv-records.component';
import { FacultyReviewComponent } from './features/faculty/review/faculty-review.component';
import { FacultyStudentsComponent } from './features/faculty/students/faculty-students.component';
import { ApprovedComponent } from './features/approved/approved.component';
import { PlacementCrmComponent } from './features/placement-crm/placement-crm.component';
import { JobFinderComponent } from './features/job-finder/job-finder.component';
import { ProgramsListComponent } from './features/admin/programs/programs-list/programs-list.component';
import { ProgramFormComponent } from './features/admin/programs/program-form/program-form.component';
import { BatchManagementComponent } from './features/admin/batches/batch-management.component';
import { TeacherAssignmentComponent } from './features/admin/teacher-assignment/teacher-assignment.component';
import { AdminIntegrationsComponent } from './features/admin/integrations/integrations.component';
import { AdminUsersComponent } from './features/admin/users/admin-users.component';
import { RequestAnalyticsComponent } from './features/admin/request-analytics/request-analytics.component';
import { MenuAccessComponent } from './features/admin/menu-access/menu-access.component';

export const routes: Routes = [
  { path: 'login', component: LoginComponent },
  { path: 'forgot-password', component: ForgotPasswordComponent },
  { path: 'reset-password', component: ResetPasswordComponent },
  {
    path: '',
    component: PortalLayoutComponent,
    canActivate: [authGuard],
    children: [
      { path: '', component: HomeRedirectComponent, pathMatch: 'full' },
      {
        path: 'wizard',
        component: WizardShellComponent,
        canActivate: [menuGuard('student_form')],
        children: [
          { path: '', redirectTo: 'personal-info', pathMatch: 'full' },
          { path: 'personal-info', component: PersonalInfoComponent, canDeactivate: [autosaveGuard] },
          { path: 'contact-links', component: ContactLinksComponent, canDeactivate: [autosaveGuard] },
          { path: 'career-summary', component: CareerSummaryComponent, canDeactivate: [autosaveGuard] },
          { path: 'target-job-roles', redirectTo: 'career-summary' },
          { path: 'professional-summary', redirectTo: 'career-summary' },
          { path: 'education', component: EducationComponent, canDeactivate: [autosaveGuard] },
          { path: 'software-skills', component: SoftwareSkillsComponent, canDeactivate: [autosaveGuard] },
          { path: 'projects', component: ProjectsComponent, canDeactivate: [autosaveGuard] },
          { path: 'experience', component: ExperienceComponent, canDeactivate: [autosaveGuard] },
          { path: 'certifications', component: CertificationsComponent, canDeactivate: [autosaveGuard] },
          { path: 'awards', component: AwardsComponent, canDeactivate: [autosaveGuard] },
          { path: 'soft-skills', component: SoftSkillsComponent, canDeactivate: [autosaveGuard] },
          { path: 'declaration', component: DeclarationComponent },
        ],
      },
      { path: 'resume-preview', component: ResumePreviewComponent, canActivate: [menuGuard('generate_resume')] },
      { path: 'opportunities', component: OpportunitiesComponent, canActivate: [menuGuard('opportunities')] },
      { path: 'application-history', component: ApplicationHistoryComponent, canActivate: [menuGuard('application_history')] },
      { path: 'cv-records', component: CvRecordsComponent, canActivate: [menuGuard('cv_records')] },
      { path: 'faculty/review', component: FacultyReviewComponent, canActivate: [menuGuard('resume_review')] },
      { path: 'faculty/students', component: FacultyStudentsComponent, canActivate: [menuGuard('students')] },
      { path: 'approved', component: ApprovedComponent, canActivate: [menuGuard('approved_submissions')] },
      { path: 'placement-crm', component: PlacementCrmComponent, canActivate: [menuGuard('placement_crm')] },
      { path: 'job-finder', component: JobFinderComponent, canActivate: [menuGuard('ai_job_finder')] },
      {
        path: 'admin/programs',
        canActivate: [menuGuard('programs')],
        children: [
          { path: '', component: ProgramsListComponent },
          { path: 'new', component: ProgramFormComponent },
          { path: ':id', component: ProgramFormComponent },
        ],
      },
      { path: 'admin/batches', component: BatchManagementComponent, canActivate: [menuGuard('batches')] },
      { path: 'admin/teacher-assignment', component: TeacherAssignmentComponent, canActivate: [menuGuard('teacher_assignment')] },
      { path: 'admin/integrations', component: AdminIntegrationsComponent, canActivate: [menuGuard('integrations')] },
      { path: 'admin/users', component: AdminUsersComponent, canActivate: [menuGuard('user_management')] },
      { path: 'admin/requests', component: RequestAnalyticsComponent, canActivate: [menuGuard('request_analytics')] },
      { path: 'admin/menu-access', component: MenuAccessComponent, canActivate: [roleGuard('super_admin')] },
    ],
  },
  { path: '**', redirectTo: '' },
];
