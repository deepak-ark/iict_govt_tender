import { Component, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../../core/services/auth.service';
import { extractErrorMessage } from '../../../core/utils/error.utils';

@Component({
  selector: 'app-forgot-password',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './forgot-password.component.html',
  styleUrl: './forgot-password.component.scss',
})
export class ForgotPasswordComponent {
  email = '';
  loading = signal(false);
  error = signal<string | null>(null);
  success = signal(false);
  emailSent = signal(false);
  resetUrl = signal<string | null>(null);

  constructor(private auth: AuthService) { }

  submit(): void {
    const trimmed = (this.email ?? '').trim();
    if (!trimmed) {
      this.error.set('Please enter your email address.');
      return;
    }

    this.loading.set(true);
    this.error.set(null);

    this.auth.forgotPassword(trimmed).subscribe({
      next: (res) => {
        this.loading.set(false);
        this.success.set(true);
        this.emailSent.set(res.email_sent);
        this.resetUrl.set(res.reset_url ?? (res.reset_token ? `/reset-password?token=${res.reset_token}` : null));
      },
      error: (err) => {
        this.loading.set(false);
        this.error.set(extractErrorMessage(err, 'Unable to process your request. Please try again.'));
      },
    });
  }
}
