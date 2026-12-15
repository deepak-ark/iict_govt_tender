/** Everything shown in the app is in India Standard Time (UTC+05:30), whatever zone the browser or machine is set to. */
export const IST_TIME_ZONE = 'Asia/Kolkata';
export const IST_OFFSET = '+0530';

const partsFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: IST_TIME_ZONE, year: 'numeric', month: '2-digit', day: '2-digit',
});

/** Today's date in IST as YYYY-MM-DD. */
export function istToday(now: Date = new Date()): string {
  return partsFormatter.format(now);
}

/** The current year in IST. */
export function istYear(now: Date = new Date()): number {
  return Number(istToday(now).slice(0, 4));
}

/** A date value as YYYY-MM-DD in IST (used for exports). */
export function istDateString(value: Date): string {
  return istToday(value);
}

/** 'Mon YYYY' for a YYYY-MM value or an ISO timestamp, read in IST. Returns the input if it is not a date. */
export function istMonthLabel(value: string): string {
  const d = /^\d{4}-\d{2}$/.test(value) ? new Date(`${value}-01T12:00:00+05:30`) : new Date(value);
  return isNaN(d.getTime()) ? value : d.toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: IST_TIME_ZONE });
}
