import { Fragment } from "react";
import { Link } from "react-router";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { type PageAnswer, Refusal } from "./api";
import { type SettingsData, tabLabel } from "./pages/Settings";

export interface Crumb {
  label: string;
  to?: string;
}

const DRAWN: Record<string, string> = {
  "/": "Jobs",
  "/tools": "Tools",
  "/tunnels": "Tunnels",
};

/** The heading of a page that could not be shown: Not found, Forbidden, or Error. */
export function problemTitle(error: unknown): string {
  if (!(error instanceof Refusal)) return "Error";
  return error.status === 404 ? "Not found" : error.status === 403 ? "Forbidden" : "Error";
}

/**
 * Where the page on screen sits below "Dashboard": its ancestors as links, then its own name.
 * A failed refresh keeps the last answer on screen, so the answer wins over the error, as in the page itself.
 */
export function trailFor(here: string, answer: PageAnswer | undefined, error: unknown): Crumb[] {
  if (!answer) return error ? [{ label: problemTitle(error) }] : [];
  const run = /^\/jobs\/([^/]+)\/runs\/([^/]+)$/.exec(here);
  const job = run ?? /^\/jobs\/([^/]+)$/.exec(here);
  if (job) {
    const name: Crumb = { label: decodeURIComponent(job[1]), to: run ? `/jobs/${job[1]}` : undefined };
    return [{ label: "Jobs", to: "/" }, name, ...(run ? [{ label: decodeURIComponent(run[2]) }] : [])];
  }
  if (answer.kind === "data" && /^\/settings(\/|$)/.test(here)) {
    return [{ label: "Settings", to: "/settings" }, { label: tabLabel(answer.data as SettingsData) }];
  }
  if (answer.kind === "html") return [{ label: answer.title }];
  return [{ label: DRAWN[here] ?? "Not found" }];
}

/** The bar above every page: the menu button at phone width, the trail, and when the page last refreshed. */
export function HeaderBar({ trail, refreshed, every }: { trail: Crumb[]; refreshed: string; every: number }) {
  return (
    <header className="sticky top-0 z-10 flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 border-b bg-background px-4 py-2 md:px-6">
      <SidebarTrigger className="-ml-1 md:hidden" aria-label="Open menu" />
      <Breadcrumb className="min-w-0">
        <BreadcrumbList>
          <BreadcrumbItem>Dashboard</BreadcrumbItem>
          {trail.map((crumb) => (
            <Fragment key={crumb.to ?? `page:${crumb.label}`}>
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                {crumb.to ? (
                  <BreadcrumbLink asChild>
                    <Link to={crumb.to}>{crumb.label}</Link>
                  </BreadcrumbLink>
                ) : (
                  <BreadcrumbPage>{crumb.label}</BreadcrumbPage>
                )}
              </BreadcrumbItem>
            </Fragment>
          ))}
        </BreadcrumbList>
      </Breadcrumb>
      <span className="ml-auto text-muted-foreground text-xs tabular-nums">
        {`refreshed ${refreshed} · every ${every} s`}
      </span>
    </header>
  );
}
