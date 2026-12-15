import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ProgramsService } from '../../../../core/services/programs.service';
import { Program } from '../../../../core/models/domain.models';
import { DataGridComponent, GridCellDirective, GridColumn } from '../../../../shared/data-grid/data-grid.component';
import { ProgramFormModalComponent } from '../../modals/program-form-modal.component';
import { BatchFormModalComponent } from '../../modals/batch-form-modal.component';
import { BulkField, BulkUploadModalComponent } from '../../../../shared/bulk-upload/bulk-upload-modal.component';

/** Programs as a grid. Each row shows how many batches (and students) the programme
 * has, with Add Batch right there and a link through to its batches. */
@Component({
  selector: 'app-programs-list',
  standalone: true,
  imports: [
    CommonModule, RouterLink, DataGridComponent, GridCellDirective, ProgramFormModalComponent, BatchFormModalComponent,
    BulkUploadModalComponent,
  ],
  templateUrl: './programs-list.component.html',
  styleUrl: './programs-list.component.scss',
})
export class ProgramsListComponent implements OnInit {
  programs: Program[] = [];
  loading = true;
  showAddProgram = false;
  /** The programme an Add Batch popup is open for. */
  addBatchFor: Program | null = null;
  notice: string | null = null;
  /** The program being edited in the popup. */
  editProgram: Program | null = null;
  bulkOpen = false;

  readonly bulkFields: BulkField[] = [
    { header: 'Program Name', key: 'name', required: true, sample: 'UG Diploma in Game Design' },
    { header: 'Program Code', key: 'code', required: true, sample: 'UG-GAME' },
    { header: 'Duration', key: 'duration_label', aliases: ['duration_label'], sample: '24 Months' },
    { header: 'Tagline', key: 'tagline', sample: 'From Imagination to Interactive Reality' },
    { header: 'Short Description', key: 'short_description', sample: 'Learn to design and build games.' },
    { header: 'GitHub URL', key: 'github_url', sample: 'https://github.com/iict' },
    { header: 'YouTube URL', key: 'youtube_url', sample: 'https://youtube.com/@iict' },
    { header: 'ArtStation URL', key: 'artstation_url', sample: '' },
    { header: 'Behance URL', key: 'behance_url', sample: '' },
    { header: 'Career Targets', key: 'career_targets', aliases: ['Career Opportunities', 'Job Targets', 'Career Roles'], sample: '3D Artist; Animator; VFX Artist' },
  ];
  readonly sendBulk = (rows: Record<string, string>[]) => this.programsService.bulkUpload(rows);

  get existingProgramNames(): string[] {
    return this.programs.map((p) => p.name);
  }

  get existingProgramCodes(): string[] {
    return this.programs.map((p) => p.code);
  }

  readonly columns: GridColumn[] = [
    { key: 'name', label: 'Program', filterable: true },
    { key: 'code', label: 'Code', filterable: true },
    { key: 'duration_label', label: 'Duration', filterable: true },
    { key: 'status', label: 'Status', filterable: true },
    { key: 'batch_count', label: 'Batches', align: 'center', value: (p: Program) => p.batch_count ?? 0 },
    { key: 'student_count', label: 'Students', align: 'center', value: (p: Program) => p.student_count ?? 0 },
    { key: 'actions', label: 'Actions', sortable: false, width: '220px' },
  ];

  constructor(private programsService: ProgramsService, private router: Router) {}

  ngOnInit(): void {
    this.reload();
  }

  reload(): void {
    this.programsService.listPrograms().subscribe((programs) => {
      this.programs = programs;
      this.loading = false;
    });
  }

  publish(program: Program): void {
    this.programsService.publishProgram(program.id).subscribe((updated) => {
      program.status = updated.status;
      this.programs = [...this.programs];
    });
  }

  /** View and manage every batch of a programme. */
  openBatches(program: Program): void {
    this.router.navigate(['/admin/batches'], { queryParams: { program: program.id } });
  }

  onProgramCreated(program: Program): void {
    this.showAddProgram = false;
    this.notice = `Program "${program.name}" created. Use Details to add objectives, features and career roles.`;
    this.reload();
  }

  onProgramUpdated(program: Program): void {
    this.editProgram = null;
    this.notice = `Program "${program.name}" was updated.`;
    this.reload();
  }

  onBatchCreated(): void {
    const name = this.addBatchFor?.name;
    this.addBatchFor = null;
    this.notice = `Batch added to "${name}".`;
    this.reload();
  }
}
