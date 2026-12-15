import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

export interface LinkedInConfig {
  is_configured: boolean;
  client_id: string | null;
  redirect_uri: string;
}

@Injectable({ providedIn: 'root' })
export class IntegrationsService {
  private readonly base = `${environment.apiBaseUrl}/integrations/linkedin`;

  constructor(private http: HttpClient) {}

  // Student-facing
  getAuthorizeUrl() {
    return this.http.get<{ authorize_url: string }>(`${this.base}/authorize-url`);
  }

  // Admin-facing (super_admin only)
  getConfig() {
    return this.http.get<LinkedInConfig>(`${this.base}/config`);
  }

  updateConfig(clientId: string, clientSecret: string) {
    return this.http.put<LinkedInConfig>(`${this.base}/config`, { client_id: clientId, client_secret: clientSecret });
  }
}
