import { Component, EventEmitter, Input, Output } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Point } from '../../../../core/models/domain.models';

/** One dynamic bullet-point section (Objectives / Key Course Features /
 * Why Choose Us / Enrollment Process). Every field group in the program
 * form is one of these — a running list plus a "+ Add" control, never a
 * fixed number of inputs. */
@Component({
  selector: 'app-point-list-editor',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './point-list-editor.component.html',
  styleUrl: './point-list-editor.component.scss',
})
export class PointListEditorComponent {
  @Input() title = '';
  @Input() placeholder = 'Add a point…';
  @Input() items: Point[] = [];
  @Input() busy = false;
  @Output() add = new EventEmitter<string>();
  @Output() remove = new EventEmitter<number>();

  draft = '';

  submit(): void {
    const text = this.draft.trim();
    if (!text) return;
    this.add.emit(text);
    this.draft = '';
  }
}
