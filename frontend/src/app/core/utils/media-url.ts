import { environment } from '../../../environments/environment';

/** Backend returns relative paths like "/media/program-covers/xyz.png" —
 * this resolves them against the API's own origin so images load correctly
 * even when the Angular dev server and API run on different ports. */
export function mediaUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  return `${environment.apiOrigin}${path}`;
}
