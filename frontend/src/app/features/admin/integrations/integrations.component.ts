import { Component, OnInit, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { IntegrationsService, LinkedInConfig } from '../../../core/services/integrations.service';

@Component({
  selector: 'app-admin-integrations',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './integrations.component.html',
  styleUrl: './integrations.component.scss',
})
export class AdminIntegrationsComponent implements OnInit {
  config: LinkedInConfig | null = null;
  loading = signal(true);

  clientId = '';
  clientSecret = '';
  saving = signal(false);
  saved = signal(false);
  error = signal<string | null>(null);

  constructor(private integrationsService: IntegrationsService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.integrationsService.getConfig().subscribe({
      next: (c) => {
        this.config = c;
        this.clientId = c.client_id ?? '';
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
  }

  copyRedirectUri(): void {
    if (this.config) navigator.clipboard?.writeText(this.config.redirect_uri);
  }

  save(): void {
    if (!this.clientId || !this.clientSecret) return;
    this.saving.set(true);
    this.saved.set(false);
    this.error.set(null);
    this.integrationsService.updateConfig(this.clientId, this.clientSecret).subscribe({
      next: (c) => {
        this.config = c;
        this.clientSecret = '';
        this.saving.set(false);
        this.saved.set(true);
      },
      error: (err) => {
        this.saving.set(false);
        this.error.set(err?.error?.detail?.message ?? 'Could not save LinkedIn credentials.');
      },
    });
  }
}
