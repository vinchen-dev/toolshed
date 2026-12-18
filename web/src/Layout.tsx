import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useLocation } from "react-router";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { AppSidebar } from "./AppSidebar";
import { getJSON, type PageAnswer, Refusal, type SettingsData, type Shell } from "./api";
import { busy } from "./busy";
import { Embedded } from "./Embedded";
import { HeaderBar, problemTitle, trailFor } from "./HeaderBar";
import { Loading, PageHeading, StatusContext } from "./kit";
import { Job, type JobData } from "./pages/Job";
import { Jobs, type JobsData } from "./pages/Jobs";
import { Run, type RunPageData } from "./pages/Run";
import { Settings } from "./pages/Settings";
import { Tools, type ToolsData } from "./pages/Tools";
import { Tunnels, type TunnelsData } from "./pages/Tunnels";
import { HealthBox, SetupBox } from "./StatusBox";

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
  if (!(error instanceof Refusal))
    return <p className="text-muted-foreground">The dashboard is not answering.</p>;
  if (error.status === 404) return <NotFound what={error.message} />;
  return (
    <>
      <PageHeading title={problemTitle(error)} />
      {error.status === 403 ? (
        <p>{error.message}</p>
      ) : (
        <pre className="overflow-auto rounded-xl border bg-muted p-3 font-mono text-xs">{error.message}</pre>
      )}
    </>
  );
}

function NotFound({ what }: { what: string }) {
  return (
    <>
      <PageHeading title="Not found" />
      <p className="text-muted-foreground">{what}</p>
    </>
  );
}

/** Whether two addresses show the same page: the same address, or two tabs of Settings. */
function samePage(before: string, now: string): boolean {
  const settings = /^\/settings(\/|$)/;
  return before === now || (settings.test(before) && settings.test(now));
}

/** A page the app draws itself, by its address. */
function Drawn({ here, data }: { here: string; data: unknown }) {
  if (here === "/") return <Jobs data={data as JobsData} />;
  if (here === "/tools") return <Tools data={data as ToolsData} />;
  if (here === "/tunnels") return <Tunnels data={data as TunnelsData} />;
  if (here === "/settings" || here.startsWith("/settings/"))
    return <Settings here={here} data={data as SettingsData} />;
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
    // A new query string on the same page, or another Settings tab, keeps the page on screen until the answer
    // comes, so only its content changes.
    placeholderData: (previous, previousQuery) =>
      previousQuery && samePage(String(previousQuery.queryKey[1]), here) ? previous : undefined,
  });
  const answer = page.data;
  const loading = page.isPlaceholderData || (!answer && !page.error);
  const stale = shell.data?.build && __BUILD__ !== "dev" && shell.data.build !== __BUILD__;

  useEffect(() => {
    document.title = `${answer ? answer.title : page.error ? "not found" : "loading"} - tool-shed`;
  }, [answer, page.error]);
  // A new build is picked up at the next refresh, unless a field has the cursor or a pop-up is open, and
  // otherwise at the next navigation.
  useEffect(() => {
    if (shell.dataUpdatedAt && stale && !busy()) loadBuild(shell.data?.build ?? "");
  }, [stale, shell.data?.build, shell.dataUpdatedAt]);
  const shown = useRef(`${here}${location.search}`);
  useEffect(() => {
    const now = `${here}${location.search}`;
    if (now === shown.current) return;
    shown.current = now;
    if (stale) loadBuild(shell.data?.build ?? "");
    else if (!location.hash) window.scrollTo(0, 0);
  }, [here, location.search, location.hash, stale, shell.data?.build]);

  const refreshed = page.dataUpdatedAt ? new Date(page.dataUpdatedAt).toTimeString().slice(0, 8) : "-";
  const status = answer?.strip ? (
    <SetupBox strip={answer.strip} />
  ) : shell.data?.strip ? (
    <HealthBox health={shell.data.strip} />
  ) : null;
  return (
    <SidebarProvider>
      <AppSidebar shell={shell.data} here={here} current={answer?.current} />
      <SidebarInset className="min-w-0">
        <HeaderBar
          trail={trailFor(here, answer, page.error)}
          refreshed={refreshed}
          every={answer?.refresh_s ?? 30}
        />
        <StatusContext value={status}>
          <main
            id="main"
            data-stamp={page.isPlaceholderData ? undefined : answer?.stamp}
            aria-busy={loading || undefined}
            className="mx-auto w-full min-w-0 max-w-[1440px] px-4 pt-5 pb-8 md:px-6 md:pt-6"
          >
            {answer ? (
              <div className="animate-in fade-in duration-200">
                {answer.kind === "data" ? (
                  <Drawn here={here} data={answer.data} />
                ) : (
                  <Embedded key={`${here}${location.search}`} head={answer.head ?? ""} html={answer.html} />
                )}
              </div>
            ) : page.error ? (
              <Problem error={page.error} />
            ) : (
              <Loading page />
            )}
          </main>
        </StatusContext>
      </SidebarInset>
    </SidebarProvider>
  );
}
