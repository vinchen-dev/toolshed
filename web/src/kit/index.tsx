/** The pieces every drawn page of the dashboard is built from, on the shadcn/ui components. */
import { cva } from "class-variance-authority";
import { CircleX, Info } from "lucide-react";
import { createContext, type ReactNode, useContext, useEffect, useId, useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type { SettingsData } from "../api";
import { epochSeconds, untilText } from "../time";

// A tool component takes the shared components from here, never from their own files.
export { Badge } from "@/components/ui/badge";
export { Button } from "@/components/ui/button";
export {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
export {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const pill = cva("gap-1.5 font-semibold", {
  variants: {
    kind: {
      ok: "bg-ok-wash text-ok",
      fail: "bg-fail-wash text-fail",
      running: "bg-run-wash text-run",
      warn: "bg-run-wash text-run",
      never: "bg-muted text-muted-foreground",
      off: "bg-muted text-muted-foreground",
    },
  },
});
type Kind = "ok" | "fail" | "running" | "warn" | "never" | "off";
const KINDS: readonly string[] = ["ok", "fail", "running", "warn", "never", "off"];

/** A state as a coloured badge with a dot; a kind the kit does not know looks like "off". */
export function Pill({ kind, children }: { kind: string; children: ReactNode }) {
  const known = (KINDS.includes(kind) ? kind : "off") as Kind;
  return (
    <Badge className={pill({ kind: known })} data-kind={known}>
      <span
        aria-hidden="true"
        className={cn(
          "size-1.5 shrink-0 rounded-full bg-current",
          known === "running" && "motion-safe:animate-pulse",
        )}
      />
      {children}
    </Badge>
  );
}

/** A run's state: running, never run, ok or failed. */
export function StatusPill({
  latest,
  running = false,
}: {
  latest: { ok: boolean } | null;
  running?: boolean;
}) {
  if (running) return <Pill kind="running">running</Pill>;
  if (latest === null) return <Pill kind="never">never run</Pill>;
  return latest.ok ? <Pill kind="ok">ok</Pill> : <Pill kind="fail">failed</Pill>;
}

/** A recorded time as the server wrote it, to the second: "2026-12-17 09:30:00". */
export function when(iso: string | null): string {
  return iso ? iso.slice(0, 19).replace("T", " ") : "-";
}

/** Ticks every second: "in 4 min 12 s", or "due now". */
export function Countdown({ due }: { due: string | null }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  if (due === null) return <>due now</>;
  const at = epochSeconds(due);
  return (
    <span className="countdown" data-due={at}>
      {untilText(Math.round(at - now / 1000))}
    </span>
  );
}

export interface Notice {
  text: string;
  error: boolean;
}

/** What an action answered, shown once: a notice, announced politely, or an error, announced at once. */
export function NoticeLine({ notice }: { notice: Notice | null }) {
  if (!notice) return null;
  const Icon = notice.error ? CircleX : Info;
  return (
    <Alert
      role={notice.error ? "alert" : "status"}
      variant={notice.error ? "destructive" : "default"}
      className="my-3 rounded-xl px-4 py-3"
    >
      <Icon aria-hidden="true" />
      <AlertDescription className={notice.error ? "" : "text-foreground"}>{notice.text}</AlertDescription>
    </Alert>
  );
}

/** The status box the shell gives the page on screen, which its heading shows. */
export const StatusContext = createContext<ReactNode>(null);

/** A drawn page's heading: its title with any badge or count beside it, a subtitle, then the status box. */
export function PageHeading({
  title,
  subtitle,
  children,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  children?: ReactNode;
}) {
  const status = useContext(StatusContext);
  return (
    <div className="mb-5 flex flex-col gap-4">
      <div>
        <h1 className="flex flex-wrap items-center gap-x-2.5 gap-y-1 font-semibold text-[22px] leading-tight tracking-tight">
          {title} {children}
        </h1>
        {subtitle && <p className="mt-1 text-muted-foreground wrap-anywhere">{subtitle}</p>}
      </div>
      {status}
    </div>
  );
}

/** A number shown muted beside a heading, such as how many jobs the page lists. */
export function Count({ n }: { n: number }) {
  return <span className="font-medium text-muted-foreground text-sm tabular-nums">{n}</span>;
}

/** One titled part of a page as a card: the title (with a note such as a count) is its name for screen readers.
 * A `flush` card lets a table inside run to its edges. */
export function SectionCard({
  title,
  note,
  description,
  headingId,
  flush = false,
  children,
}: {
  title: ReactNode;
  note?: ReactNode;
  description?: ReactNode;
  /** The heading's id, for a section a link may point at; a generated one otherwise. */
  headingId?: string;
  flush?: boolean;
  children: ReactNode;
}) {
  const generated = useId();
  const id = headingId ?? generated;
  return (
    <Card role="region" aria-labelledby={id} className={cn("mb-5 gap-0", flush && "pb-0")}>
      <CardHeader className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b">
        <h2 id={id} className="font-semibold text-[15px] leading-snug">
          {title}
          {note !== undefined && (
            <>
              {" "}
              <small className="font-normal text-[13px] text-muted-foreground">{note}</small>
            </>
          )}
        </h2>
        {description && <p className="text-muted-foreground">{description}</p>}
      </CardHeader>
      <CardContent className={flush ? "px-0" : "pt-4"}>{children}</CardContent>
    </Card>
  );
}

/** A page's line of facts under its heading, named for screen readers; its children are `Fact`s and actions. */
export function DetailsLine({ label, children }: { label: string; children: ReactNode }) {
  return (
    // biome-ignore lint/a11y/useSemanticElements: a named row of facts and a button, not a form, so no fieldset
    <div
      role="group"
      aria-label={label}
      className="mb-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-muted-foreground"
    >
      {children}
    </div>
  );
}

/** A fact in a details line: a muted label with its value in the text colour. */
export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span>
      {label} <b className="font-semibold text-foreground">{children}</b>
    </span>
  );
}

/** A table in a bordered frame that scrolls inside it, for tables within a card's text. */
export function TableFrame({ children }: { children: ReactNode }) {
  return (
    <div className="my-2 overflow-hidden rounded-lg border *:data-[slot=table-container]:max-h-[calc(100vh-150px)] *:data-[slot=table-container]:overflow-y-auto">
      {children}
    </div>
  );
}

/** The header cell look of a framed table: small, muted and kept in view while its rows scroll. */
export const FRAME_HEAD = "sticky top-0 z-[1] h-8 bg-muted px-3 font-medium text-muted-foreground text-xs";

/** Why a job will not run: its feature is switched off, or else it is disabled. */
export function Stopped({ offFeature }: { offFeature: string | null }) {
  if (offFeature) {
    return (
      <span className="whitespace-normal text-muted-foreground">
        off: feature {offFeature} is off ·{" "}
        <code className="rounded bg-muted px-1 font-mono text-xs">shed features on {offFeature}</code>
      </span>
    );
  }
  return <span className="text-muted-foreground">disabled</span>;
}

/** The Settings tab the address names: `/settings/<key>`, or the first tab for `/settings` itself. */
export function shownTab(here: string, data: SettingsData): string {
  return here.split("/")[2] || (data.tabs[0]?.key ?? data.tab);
}

/** The label of the tab the address names, which the trail ends with even before that tab's data lands. */
export function tabLabel(here: string, data: SettingsData): string {
  const key = shownTab(here, data);
  return data.tabs.find((tab) => tab.key === key)?.label ?? key;
}

/** A card's worth of grey bars. */
function LoadingCard() {
  return (
    <div className="flex flex-col gap-3 rounded-xl border p-4">
      <Skeleton className="h-5 w-40 max-w-full" />
      <Skeleton className="h-4 w-full" />
      <Skeleton className="h-4 w-11/12" />
      <Skeleton className="h-4 w-3/4" />
    </div>
  );
}

/** What a page, or a Settings tab, shows while its answer is on the way: pulsing bars, announced as loading.
 * They fade in after 150 ms, so an answer that comes sooner never flashes them (reduced motion shows them still). */
export function Loading({ page = false }: { page?: boolean }) {
  return (
    <div
      role="status"
      aria-label="Loading"
      className="flex flex-col gap-5 animate-in fade-in fill-mode-backwards delay-150 duration-300"
    >
      {page && (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-7 w-56 max-w-full" />
          <Skeleton className="h-4 w-96 max-w-full" />
        </div>
      )}
      <LoadingCard />
      <LoadingCard />
    </div>
  );
}
