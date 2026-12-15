/**
 * Validates and normalizes web links.
 * Detects empty, placeholder, template, and dead root URLs.
 */

const DUMMY_VALUES = new Set([
  '#',
  '-',
  '—',
  'n/a',
  'na',
  'none',
  'nil',
  'null',
  'undefined',
  'http://',
  'https://',
]);

const GENERIC_ROOT_HOSTS = new Set([
  'github.com',
  'linkedin.com',
  'behance.net',
  'artstation.com',
  'youtube.com',
]);

/**
 * Normalizes a URL string by ensuring it starts with http:// or https://.
 * Preserves relative /media/ links.
 */
export function normalizeUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  if (trimmed.startsWith('/media/')) return trimmed;
  return `https://${trimmed}`;
}

/**
 * Returns true only if the string is a valid, navigable web link pointing to
 * an actual profile or resource, rather than an empty, dead, or template placeholder link.
 */
export function isValidLink(raw: string | null | undefined): boolean {
  if (!raw) return false;
  const trimmed = raw.trim();
  if (!trimmed) return false;

  const lower = trimmed.toLowerCase();
  if (DUMMY_VALUES.has(lower)) return false;

  // Placeholder indicators like ellipsis, angle brackets, or generic markers
  if (
    trimmed.includes('…') ||
    trimmed.includes('...') ||
    trimmed.includes('<') ||
    trimmed.includes('>') ||
    trimmed.includes('[') ||
    trimmed.includes(']')
  ) {
    return false;
  }

  const normalized = normalizeUrl(trimmed);
  if (!normalized) return false;

  // Relative application media link (e.g. portfolio site under /media/)
  if (normalized.startsWith('/media/')) {
    return normalized.length > 7;
  }

  let parsed: URL;
  try {
    parsed = new URL(normalized);
  } catch {
    return false;
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return false;
  }

  // Must have a valid hostname with at least one dot (e.g. github.com)
  const host = parsed.hostname.toLowerCase().replace(/^www\./, '');
  if (!host || !host.includes('.') || host.endsWith('.') || host.startsWith('.')) {
    return false;
  }

  // Reject dummy or placeholder domains
  if (
    host === 'example.com' ||
    host.endsWith('.example.com') ||
    host === 'test.com' ||
    host.endsWith('.test.com') ||
    host === 'localhost'
  ) {
    return false;
  }

  const path = parsed.pathname.replace(/\/+$/, ''); // strip trailing slashes

  // Platform root checks: if pointing to bare platform homepages with no user path
  if (GENERIC_ROOT_HOSTS.has(host)) {
    if (!path || path === '') return false;
    if (host === 'linkedin.com' && (path === '/in' || path === '/pub')) return false;
    if (host === 'youtube.com' && path === '/@') return false;
  }

  return true;
}
