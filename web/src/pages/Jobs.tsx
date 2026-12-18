import { Play } from "lucide-react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAction } from "../actions";
import { Countdown, NoticeLine, PageHeading, SectionCard, StatusPill, when } from "../kit";
import { ago, took } from "../time";
import { JobsSummary } from "./JobsSummary";

export interface LatestRun {
  started: string;
  duration_ms: number;
  ok: boolean;
  error: string | null;
  summary: string;
}

export interface RecentRun {
  started: string;
  ok: boolean;
}

export interface JobCard {
  name: string;
  tool: string;
  every: string;
  enabled: boolean;
  running: boolean;
  off_feature: string | null;
  next_due: string | null;
  runs: number;
  latest: LatestRun | null;
  view: string | null;
  /** The last runs, at most 24, oldest first. */
  recent: RecentRun[];
}

export interface JobsData {
  jobs: JobCard[];
  orphans: string[];
  cron_file: string;
  sample_config?: string;
}

/** The run-now button: the job starts on its own thread and its row shows it running. */
export function RunNow({ job, run }: { job: string; run: (address: string) => Promise<unknown> }) {
  const address = `/jobs/${job}/run`;
  return (
    <form
      method="post"
      action={address}
      onSubmit={(event) => {
        event.preventDefault();
        void run(address);
      }}
    >
      <Button variant="outline" size="sm" type="submit">
        <Play aria-hidden="true" />
        Run now
      </Button>
    </form>
  );
}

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

/** When the job runs next: a countdown, or why it will not run. */
function Next({ job }: { job: JobCard }) {
  if (job.off_feature || !job.enabled) return <Stopped offFeature={job.off_feature} />;
  return <Countdown due={job.next_due} />;
}

/** The last runs as bars, oldest on the left: green ok, red failed, announced as how many passed. */
function RunStrip({ runs }: { runs: RecentRun[] }) {
  if (runs.length === 0) return <span className="text-muted-foreground">no runs yet</span>;
  const ok = runs.filter((r) => r.ok).length;
  return (
    <span role="img" aria-label={`${ok} of ${runs.length} runs ok`} className="inline-flex items-end gap-0.5">
      {runs.map((r) => (
        <span
          key={r.started}
          title={`${when(r.started)} · ${r.ok ? "ok" : "failed"}`}
          className={`h-[18px] w-1 rounded-[1px] ${r.ok ? "bg-ok" : "bg-bar-fail"}`}
        />
      ))}
    </span>
  );
}

function JobRow({ job, run }: { job: JobCard; run: (address: string) => Promise<unknown> }) {
  const latest = job.latest;
  return (
    <TableRow>
      <TableHead scope="row" className="h-auto whitespace-normal py-2.5 font-normal">
        <Link to={`/jobs/${job.name}`} className="font-semibold hover:underline">
          {job.name}
        </Link>
        <div className="text-muted-foreground text-xs">
          {job.tool} · every {job.every}
          {job.view && (
            <>
              {" · "}
              <Link to={`/view/${job.name}`} className="underline-offset-2 hover:underline">
                {job.view}
              </Link>
            </>
          )}
        </div>
      </TableHead>
      <TableCell>
        <StatusPill latest={latest} running={job.running} />
      </TableCell>
      <TableCell>
        <RunStrip runs={job.recent} />
      </TableCell>
      <TableCell>
        {latest ? (
          <>
            <div title={when(latest.started)}>{ago(latest.started, Date.now())}</div>
            <div className="text-muted-foreground text-xs">{took(latest.duration_ms)}</div>
          </>
        ) : (
          <span className="text-muted-foreground">not run yet</span>
        )}
      </TableCell>
      <TableCell className="tabular-nums">
        <Next job={job} />
      </TableCell>
      <TableCell className="whitespace-normal">
        {latest ? (
          <p className="line-clamp-2 break-words" title={latest.summary}>
            {latest.summary}
          </p>
        ) : (
          <span className="text-muted-foreground">no result yet</span>
        )}
      </TableCell>
      <TableCell className="text-right">
        <RunNow job={job.name} run={run} />
      </TableCell>
    </TableRow>
  );
}

/** Column widths from the spec, as guides a column's content can widen; narrower than 900px, the table scrolls. */
const COLUMNS: [string, string][] = [
  ["Job", "17%"],
  ["Status", "8%"],
  ["Last 24 runs", "15%"],
  ["Last run", "11%"],
  ["Next", "11%"],
  ["Latest result", "28%"],
  ["Action", "10%"],
];

function JobsTable({ jobs, run }: { jobs: JobCard[]; run: (address: string) => Promise<unknown> }) {
  return (
    <SectionCard title="Scheduled jobs" description="last 24 runs, oldest on the left" flush>
      <Table className="min-w-[900px] text-[13.5px]">
        <colgroup>
          {COLUMNS.map(([name, width]) => (
            <col key={name} style={{ width }} />
          ))}
        </colgroup>
        <TableHeader className="bg-muted/50">
          <TableRow>
            {COLUMNS.map(([name]) => (
              <TableHead key={name} className="text-muted-foreground text-xs first:pl-4">
                {name === "Action" ? <span className="sr-only">Action</span> : name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody className="[&_td:last-child]:pr-4 [&_th]:pl-4">
          {jobs.map((job) => (
            <JobRow key={job.name} job={job} run={run} />
          ))}
        </TableBody>
      </Table>
    </SectionCard>
  );
}

function NoJobs({ data }: { data: JobsData }) {
  return (
    <Card role="group" aria-labelledby="no-jobs" className="max-w-3xl">
      <CardHeader>
        <CardTitle id="no-jobs" className="font-semibold">
          No jobs yet
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p>
          Add one <code className="rounded bg-muted px-1 font-mono text-xs">{"[jobs.<name>]"}</code> table per
          job to <code className="rounded bg-muted px-1 font-mono text-xs">{data.cron_file}</code>, for
          example:
        </p>
        <pre className="overflow-auto rounded-lg border bg-muted/50 p-3 font-mono text-xs">
          {data.sample_config}
        </pre>
        <p className="text-muted-foreground">
          Any tool from the{" "}
          <Link to="/tools" className="underline underline-offset-2">
            catalog
          </Link>{" "}
          works; <code className="rounded bg-muted px-1 font-mono text-xs">args</code> are its flags in
          snake_case. The page picks the job up on its next refresh.
        </p>
      </CardContent>
    </Card>
  );
}

/** The Jobs page: the summary cards, then one row per job with its run strip, its next run and run-now. */
export function Jobs({ data }: { data: JobsData }) {
  const { notice, run } = useAction();
  return (
    <>
      <PageHeading title="Jobs" subtitle={`Scheduled from ${data.cron_file}`} />
      <NoticeLine notice={notice} />
      {data.jobs.length > 0 ? (
        <>
          <JobsSummary jobs={data.jobs} />
          <JobsTable jobs={data.jobs} run={run} />
        </>
      ) : (
        <NoJobs data={data} />
      )}
      {data.orphans.length > 0 && (
        <p className="mt-4 text-muted-foreground">
          runs kept for jobs no longer configured: {data.orphans.join(", ")}
        </p>
      )}
    </>
  );
}
