import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { JobsService } from '../../core/services/jobs.service';
import { ProgramsService } from '../../core/services/programs.service';
import { ExtractionRun, JobSource, Program, SchedulerConfig } from '../../core/models/domain.models';

@Component({
  selector: 'app-placement-crm',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './placement-crm.component.html',
})
export class PlacementCrmComponent implements OnInit {
  programs: Program[] = [];
  jobSources: JobSource[] = [];
  runs: ExtractionRun[] = [];
  schedulerConfig: SchedulerConfig | null = null;
  cronDraft = '';

  newSource: { program_id: number | null; label: string; url: string; cron_override: string } = {
    program_id: null, label: '', url: '', cron_override: '',
  };

  runningNow = signal<number | null>(null);
  savingSchedule = signal(false);
  scheduleSaved = signal(false);

  constructor(private jobsService: JobsService, private programsService: ProgramsService) {}

  ngOnInit(): void {
    this.programsService.listPrograms().subscribe((p) => (this.programs = p));
    this.loadSources();
    this.loadRuns();
    this.jobsService.getSchedulerConfig().subscribe((cfg) => {
      this.schedulerConfig = cfg;
      this.cronDraft = cfg.default_cron;
    });
  }

  loadSources(): void {
    this.jobsService.listJobSources().subscribe((s) => (this.jobSources = s));
  }

  loadRuns(): void {
    this.jobsService.listExtractionRuns().subscribe((r) => (this.runs = r));
  }

  addSource(): void {
    if (!this.newSource.program_id || !this.newSource.label || !this.newSource.url) return;
    this.jobsService
      .createJobSource({
        program_id: this.newSource.program_id,
        label: this.newSource.label,
        url: this.newSource.url,
        cron_override: this.newSource.cron_override || null,
      })
      .subscribe(() => {
        this.newSource = { program_id: null, label: '', url: '', cron_override: '' };
        this.loadSources();
      });
  }

  runNow(source: JobSource): void {
    this.runningNow.set(source.id);
    this.jobsService.runNow(source.id).subscribe(() => {
      // The task runs asynchronously on a Celery worker; refresh the log after a beat.
      setTimeout(() => {
        this.loadRuns();
        this.loadSources();
        this.runningNow.set(null);
      }, 4000);
    });
  }

  deactivate(source: JobSource): void {
    this.jobsService.deactivateJobSource(source.id).subscribe(() => this.loadSources());
  }

  saveSchedule(): void {
    this.savingSchedule.set(true);
    this.scheduleSaved.set(false);
    this.jobsService.updateSchedulerConfig(this.cronDraft).subscribe({
      next: (cfg) => {
        this.schedulerConfig = cfg;
        this.savingSchedule.set(false);
        this.scheduleSaved.set(true);
      },
      error: () => this.savingSchedule.set(false),
    });
  }

  programName(id: number): string {
    return this.programs.find((p) => p.id === id)?.name ?? `Program #${id}`;
  }
}
