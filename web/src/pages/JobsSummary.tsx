import type { ReactNode } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Countdown } from "../kit";
import { epochSeconds } from "../time";
import type { JobCard } from "./Jobs";

/** How many jobs there are, and how many of them will run: "all N enabled", or the parts that are not zero. */
export function scheduleCaption(jobs: JobCard[]): string {
  const off = jobs.filter((job) => job.off_feature).length;
  const disabled = jobs.filter((job) => !job.enabled && !job.off_feature).length;
  const enabled = jobs.length - off - disabled;
  if (enabled === jobs.length) return `all ${enabled} enabled`;
  const parts: [number, string][] = [
    [enabled, "enabled"],
    [disabled, "disabled"],
    [off, "off"],
  ];
  return parts
    .filter(([n]) => n > 0)
    .map(([n, word]) => `${n} ${word}`)
    .join(" · ");
}

/** The soonest next run among enabled jobs whose feature is on, and the jobs due then; a job never run is due now. */
export function nextRun(jobs: JobCard[]): { due: string | null; names: string[] } | null {
  const scheduled = jobs.filter((job) => job.enabled && !job.off_feature);
  if (scheduled.length === 0) return null;
  const at = (job: JobCard) =>
    job.next_due === null ? Number.NEGATIVE_INFINITY : Math.floor(epochSeconds(job.next_due));
  const soonest = Math.min(...scheduled.map(at));
  const due = scheduled.filter((job) => at(job) === soonest);
  return { due: due[0].next_due, names: due.map((job) => job.name) };
}

function Summary({ title, value, caption }: { title: string; value: ReactNode; caption: string }) {
  const id = `summary-${title.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <Card role="group" aria-labelledby={id} className="gap-2 py-4">
      <CardHeader>
        <CardTitle id={id} className="font-medium text-[13px] text-muted-foreground">
          {title}
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-1">
        <p className="font-semibold text-[26px] leading-none tracking-tight tabular-nums">{value}</p>
        <p className="truncate text-muted-foreground" title={caption}>
          {caption}
        </p>
      </CardContent>
    </Card>
  );
}

/** The four cards over the Jobs table, derived from the same data so they always agree with it. */
export function JobsSummary({ jobs }: { jobs: JobCard[] }) {
  const failing = jobs.filter((job) => job.latest && !job.latest.ok).map((job) => job.name);
  const running = jobs.filter((job) => job.running).map((job) => job.name);
  const next = nextRun(jobs);
  return (
    <div className="mb-5 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Summary title="Jobs" value={jobs.length} caption={scheduleCaption(jobs)} />
      <Summary
        title="Failing"
        value={failing.length}
        caption={failing.length ? failing.join(", ") : "by each job's latest run"}
      />
      <Summary
        title="Running"
        value={running.length}
        caption={running.length ? running.join(", ") : "nothing in progress"}
      />
      <Summary
        title="Next run"
        value={next ? <Countdown due={next.due} /> : "—"}
        caption={next ? next.names.join(", ") : "nothing scheduled"}
      />
    </div>
  );
}
