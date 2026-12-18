import { Link } from "react-router";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAction } from "../actions";
import {
  Countdown,
  DetailsLine,
  Fact,
  NoticeLine,
  PageHeading,
  Pill,
  SectionCard,
  StatusPill,
  when,
} from "../kit";
import { Facts, type Json } from "../kit/RenderData";
import { ResultView, type RunData } from "../kit/ResultView";
import { ago, took } from "../time";
import { RunNow } from "./Jobs";

interface HistoryRun {
  id: string;
  started: string;
  duration_ms: number;
  ok: boolean;
  error: string | null;
  summary: string;
}

export interface JobData {
  job: {
    name: string;
    tool: string;
    every: string;
    keep: number;
    cwd: string;
    enabled: boolean;
    args: { [key: string]: Json };
  };
  running: boolean;
  notice: string | null;
  view: string | null;
  off_feature: string | null;
  latest: RunData | null;
  next_due: string | null;
  runs: number;
  history: HistoryRun[];
  cron_file: string;
}

function NextRun({ data }: { data: JobData }) {
  if (data.off_feature) {
    return (
      <>
        <Pill kind="off">{`off: feature ${data.off_feature} is off`}</Pill>
        <code className="rounded bg-muted px-1 font-mono text-foreground text-xs">
          shed features on {data.off_feature}
        </code>
      </>
    );
  }
  if (!data.job.enabled) return <Pill kind="off">disabled</Pill>;
  return (
    <Fact label="next">
      <Countdown due={data.next_due} />
    </Fact>
  );
}

const HISTORY_COLUMNS = ["Run", "Started", "Status", "Took", "Summary"];

function History({ job, runs }: { job: string; runs: HistoryRun[] }) {
  const now = Date.now();
  return (
    <Table className="text-[13.5px]">
      <TableHeader className="bg-muted/50">
        <TableRow>
          {HISTORY_COLUMNS.map((name) => (
            <TableHead key={name} className="h-9 px-3 text-muted-foreground text-xs first:pl-4 last:pr-4">
              {name}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody className="[&_td]:px-3 [&_td]:py-2 [&_td:first-child]:pl-4 [&_td:last-child]:pr-4">
        {runs.map((run) => (
          <TableRow key={run.id}>
            <TableCell>
              <Link
                to={`/jobs/${job}/runs/${run.id}`}
                title={when(run.started)}
                className="font-medium underline-offset-2 hover:underline"
              >
                {ago(run.started, now)}
              </Link>
            </TableCell>
            <TableCell className="text-muted-foreground tabular-nums">{when(run.started)}</TableCell>
            <TableCell>
              <StatusPill latest={run} />
            </TableCell>
            <TableCell className="text-right tabular-nums">{took(run.duration_ms)}</TableCell>
            <TableCell className="min-w-64 whitespace-normal">{run.summary}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** One job: its state, its latest result, its history and its settings. */
export function Job({ data }: { data: JobData }) {
  const { notice, run } = useAction();
  const { job, latest } = data;
  const { name, args, ...settings } = job;
  const note = data.running ? "Running now. This page updates when it finishes." : data.notice;
  return (
    <>
      <PageHeading title={name}>
        <StatusPill latest={latest} running={data.running} />
      </PageHeading>
      <DetailsLine label="Job details">
        <Fact label="tool">{job.tool}</Fact>
        <Fact label="every">{job.every}</Fact>
        {data.view && (
          <Link to={`/view/${name}`} className="text-foreground underline underline-offset-2">
            {data.view} page
          </Link>
        )}
        {latest && (
          <span title={when(latest.started)}>
            last run <b className="font-semibold text-foreground">{ago(latest.started, Date.now())}</b> (
            {took(latest.duration_ms)})
          </span>
        )}
        <NextRun data={data} />
        <div className="ml-auto">
          <RunNow job={name} run={run} />
        </div>
      </DetailsLine>
      <NoticeLine notice={notice} />
      <NoticeLine notice={note ? { text: note, error: false } : null} />
      {latest === null ? (
        <Card className="mb-5">
          <CardContent>
            <p className="text-muted-foreground">
              No run recorded yet. Press <b className="font-semibold text-foreground">Run now</b>, or wait for
              the scheduler.
            </p>
          </CardContent>
        </Card>
      ) : (
        <>
          <SectionCard title="Latest result" note={when(latest.started)}>
            <ResultView run={latest} />
          </SectionCard>
          <SectionCard title="History" note={`${data.runs} runs`} flush>
            <History job={name} runs={data.history} />
          </SectionCard>
        </>
      )}
      <SectionCard title="Settings">
        <Facts values={settings} />
        <h3 className="mt-4 font-medium text-muted-foreground text-xs">args</h3>
        {Object.keys(args).length > 0 ? (
          <Facts values={args} />
        ) : (
          <p className="my-2 text-muted-foreground">none</p>
        )}
        <p className="mt-3 text-muted-foreground">
          Edit{" "}
          <code className="rounded bg-muted px-1 font-mono text-foreground text-xs">{data.cron_file}</code> to
          change these; the scheduler reads it on every tick.
        </p>
        <p className="mt-2 text-muted-foreground">
          Every job's schedule is in{" "}
          <Link to="/settings/jobs" className="text-foreground underline underline-offset-2">
            Settings › Jobs
          </Link>
          .
        </p>
      </SectionCard>
    </>
  );
}
