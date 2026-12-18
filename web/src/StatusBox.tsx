import { CircleAlert, CircleCheck, CircleDashed, CircleX, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Alert } from "@/components/ui/alert";
import { cn } from "@/lib/utils";
import type { Health, SetupStripData } from "./api";
import { Countdown } from "./kit";
import { ago, took } from "./time";

/** Icon and colour per state; any other state (off, or one the app does not know) is muted. */
const LOOKS: Record<string, [LucideIcon, string]> = {
  ok: [CircleCheck, "text-ok!"],
  fail: [CircleX, "text-fail!"],
  running: [CircleAlert, "text-run!"],
  warn: [CircleAlert, "text-run!"],
};

/** The box under a page's heading: its headline is the only part announced, so the ticking stats stay quiet. */
function StatusBox({ state, headline, children }: { state: string; headline: string; children?: ReactNode }) {
  const [Icon, tone] = Object.hasOwn(LOOKS, state) ? LOOKS[state] : [CircleDashed, "text-muted-foreground!"];
  return (
    <Alert
      role="group"
      aria-label="Status"
      id="status-box"
      data-state={state}
      className="rounded-xl px-4 py-3"
    >
      <Icon className={tone} aria-hidden="true" />
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 text-muted-foreground tabular-nums">
        <span role="status" className={cn("font-semibold", state === "fail" || state === "warn" ? tone : "")}>
          {headline}
        </span>
        {children}
      </div>
    </Alert>
  );
}

/** Whether anything is failing, then the stats behind that answer. */
export function HealthBox({ health }: { health: Health }) {
  const last = health.last_run;
  return (
    <StatusBox state={health.state} headline={health.headline}>
      {health.jobs > 0 && <span>{`${health.jobs} job${health.jobs !== 1 ? "s" : ""}`}</span>}
      {last && <span>{`last run ${ago(last.started, Date.now())} (${took(last.duration_ms)})`}</span>}
      {health.next_due && (
        <span>
          next <Countdown due={health.next_due} />
        </span>
      )}
    </StatusBox>
  );
}

/** The Settings page's box: what is missing or needs attention, then how many checks pass. */
export function SetupBox({ strip }: { strip: SetupStripData }) {
  return (
    <StatusBox state={strip.state} headline={strip.headline}>
      {strip.stats.map((stat) => (
        <span key={stat}>{stat}</span>
      ))}
    </StatusBox>
  );
}
