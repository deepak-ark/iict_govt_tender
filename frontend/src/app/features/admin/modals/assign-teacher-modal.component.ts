import { Component, EventEmitter, Input, OnInit, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { catchError, forkJoin, of } from 'rxjs';
import Swal from 'sweetalert2';
import { AcademicService } from '../../../core/services/academic.service';
import { Batch, Program, Teacher } from '../../../core/models/domain.models';

type BatchTileState = 'available' | 'mine' | 'other';

/** Assign Teacher popup: pick a teacher, tick any number of programs, and under each ticked program
 * tick any number of its batches — then assign them all in one go. A batch already held by another
 * teacher is shown locked (it's moved with Reassign in the grid). */
@Component({
  selector: 'app-assign-teacher-modal',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './assign-teacher-modal.component.html',
  styleUrl: './assign-teacher-modal.component.scss',
})
export class AssignTeacherModalComponent implements OnInit {
  @Input() teachers: Teacher[] = [];
  @Input() programs: Program[] = [];
  /** Pre-selects the teacher (e.g. "assign more" from one of their rows). */
  @Input() teacherId: number | null = null;
  /** Fires after an assignment so the grid behind can refresh. */
  @Output() changed = new EventEmitter<void>();
  @Output() closed = new EventEmitter<void>();

  batches: Batch[] = [];
  selectedTeacherId: number | null = null;
  /** Programs ticked, and batches ticked (across all of them). */
  selectedPrograms = new Set<number>();
  selectedBatches = new Set<number>();

  saving = signal(false);
  error = signal<string | null>(null);
  success = signal<string | null>(null);

  constructor(private academicService: AcademicService) {}

  ngOnInit(): void {
    this.selectedTeacherId = this.teacherId;
    this.loadBatches();
  }

  private loadBatches(): void {
    this.academicService.listBatches().subscribe((b) => {
      this.batches = b;
      this.openHeldPrograms();
    });
  }

  /** Opens the programs the selected teacher already has batches in, so those show as assigned. */
  private openHeldPrograms(): void {
    for (const b of this.heldBatches) this.selectedPrograms.add(b.program_id);
  }

  /** Batches the selected teacher currently holds. */
  get heldBatches(): Batch[] {
    return this.selectedTeacherId ? this.batches.filter((b) => b.current_teacher?.id === this.selectedTeacherId) : [];
  }

  /** Removes one current assignment (after confirming) and refreshes. */
  async unassign(batch: Batch): Promise<void> {
    const { isConfirmed } = await Swal.fire({
      icon: 'warning',
      title: 'Unassign this batch?',
      text: `${this.selectedTeacherName} will no longer be assigned to ${batch.name}.`,
      showCancelButton: true,
      confirmButtonText: 'Unassign',
    });
    if (!isConfirmed) return;
    this.error.set(null);
    this.success.set(null);
    this.academicService.unassignBatch(batch.id).subscribe({
      next: () => {
        this.success.set(`${batch.name} was unassigned.`);
        this.changed.emit();
        this.loadBatches();
      },
      error: (err) => this.error.set(err?.error?.detail?.message ?? 'Could not unassign this batch.'),
    });
  }

  get selectedTeacherName(): string | null {
    return this.teachers.find((t) => t.id === this.selectedTeacherId)?.full_name ?? null;
  }

  batchesOf(programId: number): Batch[] {
    return this.batches.filter((b) => b.program_id === programId);
  }

  /** available = free to assign · mine = already this teacher's · other = held by someone else (locked). */
  batchState(batch: Batch): BatchTileState {
    if (!batch.current_teacher) return 'available';
    return batch.current_teacher.id === this.selectedTeacherId ? 'mine' : 'other';
  }

  availableOf(programId: number): Batch[] {
    return this.batchesOf(programId).filter((b) => this.batchState(b) === 'available');
  }

  pickedIn(programId: number): number {
    return this.batchesOf(programId).filter((b) => this.selectedBatches.has(b.id)).length;
  }

  get pickedPrograms(): number {
    return new Set(this.batches.filter((b) => this.selectedBatches.has(b.id)).map((b) => b.program_id)).size;
  }

  onTeacherChange(): void {
    // Batches that were free for one teacher stay free for another; "mine" ones can't be picked anyway.
    this.selectedBatches = new Set([...this.selectedBatches].filter((id) => {
      const b = this.batches.find((x) => x.id === id);
      return !!b && this.batchState(b) === 'available';
    }));
    this.success.set(null);
    this.error.set(null);
    this.openHeldPrograms();
  }

  toggleProgram(programId: number): void {
    if (this.selectedPrograms.has(programId)) {
      this.selectedPrograms.delete(programId);
      for (const b of this.batchesOf(programId)) this.selectedBatches.delete(b.id);
    } else {
      this.selectedPrograms.add(programId);
    }
    this.success.set(null);
  }

  toggleBatch(batch: Batch): void {
    if (this.batchState(batch) !== 'available') return;
    this.selectedBatches.has(batch.id) ? this.selectedBatches.delete(batch.id) : this.selectedBatches.add(batch.id);
    this.success.set(null);
  }

  allPicked(programId: number): boolean {
    const free = this.availableOf(programId);
    return free.length > 0 && free.every((b) => this.selectedBatches.has(b.id));
  }

  toggleAll(programId: number): void {
    const free = this.availableOf(programId);
    if (this.allPicked(programId)) free.forEach((b) => this.selectedBatches.delete(b.id));
    else free.forEach((b) => this.selectedBatches.add(b.id));
    this.success.set(null);
  }

  /** Assigns every ticked batch to the teacher in one go; reports any that could not be assigned. */
  assign(): void {
    if (!this.selectedTeacherId) {
      this.error.set('Select a teacher first.');
      return;
    }
    const ids = [...this.selectedBatches];
    if (!ids.length) {
      this.error.set('Tick at least one batch to assign.');
      return;
    }
    this.error.set(null);
    this.success.set(null);
    this.saving.set(true);
    const teacherId = this.selectedTeacherId;
    forkJoin(ids.map((id) =>
      this.academicService.assignBatch(teacherId, id).pipe(
        catchError((err) => of({ failed: id, message: err?.error?.detail?.message ?? 'could not be assigned' })),
      ),
    )).subscribe((results) => {
      this.saving.set(false);
      const failed = results.filter((r): r is { failed: number; message: string } => !!r && 'failed' in r);
      const done = ids.length - failed.length;
      this.selectedBatches = new Set(failed.map((f) => f.failed));
      if (done) {
        const programsDone = new Set(this.batches.filter((b) => ids.includes(b.id) && !failed.some((f) => f.failed === b.id)).map((b) => b.program_id)).size;
        this.success.set(`Assigned ${done} batch${done === 1 ? '' : 'es'} across ${programsDone} program${programsDone === 1 ? '' : 's'} to ${this.selectedTeacherName}.`);
        this.changed.emit();
      }
      if (failed.length) {
        const names = failed.map((f) => this.batches.find((b) => b.id === f.failed)?.name ?? `#${f.failed}`).join(', ');
        this.error.set(`${failed.length} batch${failed.length === 1 ? '' : 'es'} could not be assigned (${names}).`);
      }
      this.loadBatches();
    });
  }

  close(): void {
    this.closed.emit();
  }
}
