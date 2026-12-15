import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AuthService } from '../../../core/services/auth.service';
import { extractErrorMessage } from '../../../core/utils/error.utils';

@Component({
  selector: 'app-reset-password',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './reset-password.component.html',
  styleUrl: './reset-password.component.scss',
})
export class ResetPasswordComponent implements OnInit {
  token = '';
  verifying = signal(true);
  tokenValid = signal(false);
  tokenError = signal<string | null>(null);
  userEmail = signal<string | null>(null);

  newPassword = '';
  confirmPassword = '';
  showPassword = false;

  loading = signal(false);
  error = signal<string | null>(null);
  resetSuccess = signal(false);

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private auth: AuthService
  ) {}

  ngOnInit(): void {
    this.route.queryParams.subscribe((params) => {
      this.token = params['token'] || '';
      if (!this.token) {
        this.verifying.set(false);
        this.tokenValid.set(false);
        this.tokenError.set('No password reset token was provided in the link.');
        return;
      }
      this.verifyToken();
    });
  }

  verifyToken(): void {
    this.verifying.set(true);
    this.tokenError.set(null);

    this.auth.verifyResetToken(this.token).subscribe({
      next: (res) => {
        this.verifying.set(false);
        this.tokenValid.set(res.valid);
        if (res.valid) {
          this.userEmail.set(res.email ?? null);
        } else {
          this.tokenError.set(res.message || 'This reset link has expired or is invalid.');
        }
      },
      error: () => {
        this.verifying.set(false);
        this.tokenValid.set(false);
        this.tokenError.set('Unable to verify reset link. It may have expired or already been used.');
      },
    });
  }

  togglePasswordVisibility(): void {
    this.showPassword = !this.showPassword;
  }

  submit(): void {
    this.error.set(null);

    if (!this.newPassword || this.newPassword.length < 8) {
      this.error.set('Password must be at least 8 characters long.');
      return;
    }

    if (this.newPassword !== this.confirmPassword) {
      this.error.set('Passwords do not match. Please ensure both fields are identical.');
      return;
    }

    this.loading.set(true);

    this.auth.resetPassword(this.token, this.newPassword).subscribe({
      next: (res) => {
        this.loading.set(false);
        this.resetSuccess.set(true);
      },
      error: (err) => {
        this.loading.set(false);
        this.error.set(
          extractErrorMessage(err, 'Failed to reset password. The link may have expired.')
        );
      },
    });
  }
}
