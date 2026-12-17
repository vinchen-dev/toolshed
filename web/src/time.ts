/** The dashboard's ways of saying a time, as src/shed/ui.py says them. */

export function ago(iso: string, nowMs: number): string {
  const seconds = (nowMs - Date.parse(iso)) / 1000;
  if (seconds < 45) return "just now";
  if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))} min ago`;
  if (seconds < 36 * 3600) return `${Math.round(seconds / 3600)} h ago`;
  return `${Math.round(seconds / 86400)} d ago`;
}

export function untilText(seconds: number): string {
  if (seconds <= 0) return "due now";
  if (seconds < 3600) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds - minutes * 60;
    return minutes ? `in ${minutes} min ${rest} s` : `in ${rest} s`;
  }
  return seconds < 36 * 3600 ? `in ${Math.round(seconds / 3600)} h` : `in ${Math.round(seconds / 86400)} d`;
}

/** Seconds to one decimal as Python formats them: an exact half rounds to even (1250 ms is "1.2"). */
function seconds(ms: number): string {
  if (ms % 500 === 250) {
    const tenths = (ms - 50) / 100;
    return ((tenths % 2 === 0 ? tenths : tenths + 1) / 10).toFixed(1);
  }
  return (ms / 1000).toFixed(1);
}

export function took(ms: number): string {
  if (ms < 1000) return `${ms} ms`;
  if (ms < 90_000) return `${seconds(ms)} s`;
  return `${Math.floor(ms / 60000)} min ${Math.round((ms % 60000) / 1000)} s`;
}

/** Seconds since the epoch, as the server writes a countdown's `data-due`. */
export function epochSeconds(iso: string): number {
  return Math.floor(Date.parse(iso) / 1000);
}

/** Rewrite every `.countdown[data-due]` under `root` for the current second. */
export function tickCountdowns(root: ParentNode): void {
  for (const el of root.querySelectorAll<HTMLElement>(".countdown[data-due]")) {
    el.textContent = untilText(Math.round(Number(el.dataset.due) - Date.now() / 1000));
  }
}
