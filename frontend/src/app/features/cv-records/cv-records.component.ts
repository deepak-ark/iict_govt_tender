import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ResumeService } from '../../core/services/resume.service';
import { ResumeAutofillService } from '../../core/services/resume-autofill.service';

@Component({
  selector: 'app-cv-records',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './cv-records.component.html',
})
export class CvRecordsComponent implements OnInit {
  resumes: any[] = [];

  constructor(private resumeService: ResumeService, private resumeAutofill: ResumeAutofillService) {}

  ngOnInit(): void {
    this.loadResumes();
  }

  private loadResumes(): void {
    this.resumeService.list().subscribe((r) => (this.resumes = r));
  }

  async onResumeSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    if (await this.resumeAutofill.uploadAndAutofill(file)) this.loadResumes();
  }
}
