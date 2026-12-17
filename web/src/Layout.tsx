import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router";
import { getJSON, type PageAnswer, Refusal, type Shell } from "./api";
import { Embedded } from "./Embedded";
import { Job, type JobData } from "./pages/Job";
import { Jobs, type JobsData } from "./pages/Jobs";
import { Run, type RunPageData } from "./pages/Run";
import { Setup, type SetupData } from "./pages/Setup";
import { Tools, type ToolsData } from "./pages/Tools";
import { Tunnels, type TunnelsData } from "./pages/Tunnels";
import { SetupStrip, Strip } from "./Strip";
import { ThemeButton } from "./ThemeButton";

const FIXED: [string, string][] = [
  ["/", "Jobs"],
  ["/tools", "Tools"],
  ["/tunnels", "Tunnels"],
  ["/setup", "Setup"],
];

function marked(href: string, here: string, current: string | undefined): boolean {
  if (href === here || (current && href === `/page/${current}`)) return true;
  return href === "/" ? here.startsWith("/jobs/") : here.startsWith(`${href}/`);
}

/** Every 3 s, ask which runs the dashboard holds; when that changes, every page and the shell refetch. */
function useStampWatch(): void {
  const client = useQueryClient();
  const seen = useRef<string | null>(null);
  const { data } = useQuery({
    queryKey: ["stamp"],
    queryFn: async () => (await getJSON<{ stamp: string }>("/api/stamp")).stamp,
    refetchInterval: 3000,
  });
  useEffect(() => {
    if (data === undefined) return;
    if (seen.current !== null && data !== seen.current) {
      void client.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "stamp" });
    }
    seen.current = data;
  }, [data, client]);
}

/** A field being typed in, or a pop-up open: a reload would lose what the owner is doing. */
function typing(): boolean {
  if (document.querySelector("dialog[open]")) return true;
  return /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName ?? "");
}

/** Reload to the build the dashboard now serves; once per build, so a build that never matches cannot loop. */
function loadBuild(build: string): void {
  try {
    if (sessionStorage.getItem("shed-reloaded-for") === build) return;
    sessionStorage.setItem("shed-reloaded-for", build);
  } catch {
    // Without storage the reload still happens; a loop needs a build that never matches, which a build prevents.
  }
  window.location.reload();
}

function Problem({ error }: { error: unknown }) {
  if (!(error instanceof Refusal)) return <p className="muted">The dashboard is not answering.</p>;
  if (error.status === 404) return <NotFound what={error.message} />;
  if (error.status === 403) {
    return (
      <>
        <h1>Forbidden</h1>
        <p>{error.message}</p>
      </>
    );
  }
  return (
    <>
      <h1>Error</h1>
      <pre>{error.message}</pre>
    </>
  );
}

function NotFound({ what }: { what: string }) {
  return (
    <>
      <h1>Not found</h1>
      <p>{what}</p>
    </>
  );
}

/** A page the app draws itself, by its address. */
function Drawn({ here, data }: { here: string; data: unknown }) {
  if (here === "/") return <Jobs data={data as JobsData} />;
  if (here === "/tools") return <Tools data={data as ToolsData} />;
  if (here === "/tunnels") return <Tunnels data={data as TunnelsData} />;
  if (here === "/setup") return <Setup data={data as SetupData} />;
  if (/^\/jobs\/[^/]+\/runs\/[^/]+$/.test(here)) return <Run data={data as RunPageData} />;
  if (/^\/jobs\/[^/]+$/.test(here)) return <Job data={data as JobData} />;
  return <NotFound what={here} />;
}

/** The frame every page shares, and the page the address names, refreshed as its answer asks. */
export function Layout() {
  useStampWatch();
  const location = useLocation();
  const here = location.pathname.replace(/\/+$/, "") || "/";
  const shell = useQuery({
    queryKey: ["shell"],
    queryFn: () => getJSON<Shell>("/api/ui/shell"),
    refetchInterval: 30_000,
  });
  const page = useQuery({
    queryKey: ["page", here, location.search],
    queryFn: () => getJSON<PageAnswer>(`/api/ui${here}${location.search}`),
    refetchInterval: (query) => (query.state.data?.refresh_s ?? 30) * 1000,
    retry: false,
    // A new query string on the same page keeps that page on screen, with its notice, until the answer comes.
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === here ? previous : undefined,
  });
  const answer = page.data;
  const stale = shell.data?.build && __BUILD__ !== "dev" && shell.data.build !== __BUILD__;

  useEffect(() => {
    document.title = `${answer ? answer.title : page.error ? "not found" : "loading"} - tool-shed`;
  }, [answer, page.error]);
  // A new build is picked up at the next refresh, unless a field has the cursor or a pop-up is open, and
  // otherwise at the next navigation.
  useEffect(() => {
    if (shell.dataUpdatedAt && stale && !typing()) loadBuild(shell.data?.build ?? "");
  }, [stale, shell.data?.build, shell.dataUpdatedAt]);
  const shown = useRef(`${here}${location.search}`);
  useEffect(() => {
    const now = `${here}${location.search}`;
    if (now === shown.current) return;
    shown.current = now;
    if (stale) loadBuild(shell.data?.build ?? "");
    else if (!location.hash) window.scrollTo(0, 0);
  }, [here, location.search, location.hash, stale, shell.data?.build]);

  const views = Object.entries(shell.data?.views ?? {}).map(([job, label]) => [`/view/${job}`, label]);
  const pages = Object.entries(shell.data?.pages ?? {}).map(([tool, label]) => [`/page/${tool}`, label]);
  const refreshed = page.dataUpdatedAt ? new Date(page.dataUpdatedAt).toTimeString().slice(0, 8) : "-";
  return (
    <>
      <nav>
        <Link className="brand" to="/">
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" aria-hidden="true">
            <path d="M4 14 16 4l12 10v14H4z" fill="#b45309" />
            <path d="M12 28V18h8v10" fill="#fde68a" />
            <path d="M2 15 16 3l14 12" fill="none" stroke="#78350f" strokeWidth="3" />
          </svg>
          tool-shed
        </Link>
        <span className="version" id="version" title="shed version">
          {shell.data ? `v${shell.data.version}` : ""}
        </span>
        {[...FIXED, ...views, ...pages].map(([href, label]) => (
          <Link key={href} to={href} aria-current={marked(href, here, answer?.current) ? "page" : undefined}>
            {label}
          </Link>
        ))}
        <span className="right">
          {shell.data && (
            <span className={`pill ${shell.data.scheduler ? "ok" : "off"}`}>
              {shell.data.scheduler ? "scheduler on" : "scheduler off"}
            </span>
          )}
          <span>{`refreshed ${refreshed}, every ${answer?.refresh_s ?? 30} s`}</span>
          <ThemeButton />
        </span>
      </nav>
      {here === "/setup" && answer?.strip ? (
        <SetupStrip strip={answer.strip} />
      ) : (
        shell.data?.strip && <Strip health={shell.data.strip} />
      )}
      <main id="main" data-stamp={answer?.stamp}>
        {answer?.kind === "data" ? (
          <Drawn here={here} data={answer.data} />
        ) : answer ? (
          <Embedded key={`${here}${location.search}`} head={answer.head ?? ""} html={answer.html} />
        ) : (
          page.error && <Problem error={page.error} />
        )}
      </main>
    </>
  );
}
