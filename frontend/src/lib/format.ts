const IST_OFFSET_MINUTES = 330;

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const pad = (n: number, width = 2) => String(n).padStart(width, '0');

/** Shifts a Date so its UTC fields read as IST wall-clock time. */
function istParts(date: Date) {
  const shifted = new Date(date.getTime() + IST_OFFSET_MINUTES * 60_000);
  return {
    year: shifted.getUTCFullYear(),
    month: shifted.getUTCMonth(),
    day: shifted.getUTCDate(),
    hours: shifted.getUTCHours(),
    minutes: shifted.getUTCMinutes(),
    seconds: shifted.getUTCSeconds(),
  };
}

/** ISO-8601 with an explicit +05:30 offset, e.g. 2026-08-12T22:10:00+05:30. */
export function toISTIso(date: Date): string {
  const p = istParts(date);
  return `${p.year}-${pad(p.month + 1)}-${pad(p.day)}T${pad(p.hours)}:${pad(p.minutes)}:${pad(p.seconds)}+05:30`;
}

export function nowIST(): string {
  return toISTIso(new Date());
}

/** Builds an IST timestamp from wall-clock values (month is 1-based). */
export function istDate(year: number, month: number, day: number, hours = 0, minutes = 0, seconds = 0): string {
  return `${year}-${pad(month)}-${pad(day)}T${pad(hours)}:${pad(minutes)}:${pad(seconds)}+05:30`;
}

/** 12 Aug 2026 */
export function formatDateIST(iso: string): string {
  const p = istParts(new Date(iso));
  return `${pad(p.day)} ${MONTHS[p.month]} ${p.year}`;
}

/** 22:10:00 IST */
export function formatTimeIST(iso: string, withSeconds = true): string {
  const p = istParts(new Date(iso));
  return `${pad(p.hours)}:${pad(p.minutes)}${withSeconds ? `:${pad(p.seconds)}` : ''} IST`;
}

/** 12 Aug 2026, 22:10 IST */
export function formatDateTimeIST(iso: string, withSeconds = false): string {
  return `${formatDateIST(iso)}, ${formatTimeIST(iso, withSeconds)}`;
}

/** Calendar day key in IST, e.g. 2026-08-12. */
export function istDayKey(iso: string): string {
  const p = istParts(new Date(iso));
  return `${p.year}-${pad(p.month + 1)}-${pad(p.day)}`;
}

export function formatRelative(iso: string, now: Date = new Date()): string {
  const diffSec = Math.round((now.getTime() - new Date(iso).getTime()) / 1000);
  if (diffSec < 0) return formatDateTimeIST(iso);
  if (diffSec < 60) return 'just now';
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'yesterday';
  if (days < 30) return `${days} days ago`;
  return formatDateIST(iso);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatCount(n: number): string {
  return n.toLocaleString('en-IN');
}

/** 0x0000002A */
export function formatOffsetHex(offset: number): string {
  return `0x${offset.toString(16).toUpperCase().padStart(8, '0')}`;
}

export function formatId(prefix: string, n: number, width = 4): string {
  return `${prefix}-${pad(n, width)}`;
}

export function truncateMiddle(value: string, keep = 8): string {
  if (value.length <= keep * 2 + 1) return value;
  return `${value.slice(0, keep)}…${value.slice(-keep)}`;
}

export function percent(part: number, total: number): number {
  if (total === 0) return 0;
  return Math.round((part / total) * 100);
}
