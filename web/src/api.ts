/** The answers of the dashboard's private API under /api/ui, written to match src/shed/ui_api.py. */

export interface LastRun {
  job: string;
  started: string;
  duration_ms: number;
}

export interface Health {
  state: string;
  headline: string;
  jobs: number;
  last_run: LastRun | null;
  next_due: string | null;
}

export interface Shell {
  version: string;
  scheduler: boolean;
  views: Record<string, string>;
  pages: Record<string, string>;
  /** Nav link address to the lucide icon name its view or page declares; links without one are absent. */
  icons: Record<string, string>;
  strip: Health | null;
  stamp: string;
  build: string;
}

export interface SetupStripData {
  state: string;
  headline: string;
  stats: string[];
}

interface PageHead {
  title: string;
  refresh_s: number;
  stamp: string;
  /** A tool page's heading and tabs. */
  head?: string;
  /** The tool whose nav link this page marks. */
  current?: string;
  /** The Settings page's setup strip, shown in the status box instead of the jobs' one. */
  strip?: SetupStripData;
}

export interface SettingsTab {
  key: string;
  label: string;
}

/** The Settings page's answer: its tabs and the key of the one on screen, beside that tab's own data. */
export interface SettingsData {
  tab: string;
  tabs: SettingsTab[];
}

/** A page whose HTML the server builds (embedded), or one the app draws itself from data. */
export type PageAnswer = PageHead & ({ kind: "html"; html: string } | { kind: "data"; data: unknown });

export interface ActionAnswer {
  notice?: string;
  error?: string;
  location?: string;
}

/** An answer with an error status: 404 names what was not found, 403 where to open the page instead. */
export class Refusal extends Error {
  constructor(
    readonly status: number,
    readonly answer: { error: string; local_url?: string },
  ) {
    super(answer.error);
  }
}

export async function getJSON<T>(url: string): Promise<T> {
  const response = await fetch(url, { cache: "no-store" });
  const body = await response.json();
  if (!response.ok) throw new Refusal(response.status, body);
  return body as T;
}

/** Post a form to the action's `/api/ui` address; the browser adds the dashboard's own Origin. */
export async function postForm(address: string, form: URLSearchParams): Promise<ActionAnswer> {
  const response = await fetch(`/api/ui${address}`, { method: "POST", body: form });
  return (await response.json()) as ActionAnswer;
}
