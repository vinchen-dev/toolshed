import { Link } from "react-router";
import { useAction } from "../actions";
import { Countdown, NoticeLine, Pill, StatusPill, when } from "../kit";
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
        <span>
          <code>shed features on {data.off_feature}</code>
        </span>
      </>
    );
  }
  if (!data.job.enabled) return <Pill kind="off">disabled</Pill>;
  return (
    <span>
      next{" "}
      <b>
        <Countdown due={data.next_due} />
      </b>
    </span>
  );
}

function History({ job, runs }: { job: string; runs: HistoryRun[] }) {
  const now = Date.now();
  return (
    <div className="scroll">
      <table className="data">
        <tbody>
          <tr>
            <th>run</th>
            <th>started</th>
            <th>status</th>
            <th>took</th>
            <th>summary</th>
          </tr>
          {runs.map((run) => (
            <tr key={run.id}>
              <td>
                <Link to={`/jobs/${job}/runs/${run.id}`} title={when(run.started)}>
                  {ago(run.started, now)}
                </Link>
              </td>
              <td>{when(run.started)}</td>
              <td>
                <StatusPill latest={run} />
              </td>
              <td className="num">{took(run.duration_ms)}</td>
              <td>{run.summary}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One job: its state, its latest result, its history and its settings. */
export function Job({ data }: { data: JobData }) {
  const { notice, run } = useAction();
  const { job, latest } = data;
  const { name, args, ...settings } = job;
  return (
    <>
      <h1>
        {name} <StatusPill latest={latest} running={data.running} />
      </h1>
      <div className="meta">
        <span>
          tool <b>{job.tool}</b>
        </span>
        <span>
          every <b>{job.every}</b>
        </span>
        {data.view && (
          <span>
            <Link to={`/view/${name}`}>{data.view} page</Link>
          </span>
        )}
        {latest && (
          <span title={when(latest.started)}>
            last run <b>{ago(latest.started, Date.now())}</b> ({took(latest.duration_ms)})
          </span>
        )}
        <NextRun data={data} />
        <RunNow job={name} run={run} />
      </div>
      <NoticeLine notice={notice} />
      {data.running ? (
        <p className="notice">Running now. This page updates when it finishes.</p>
      ) : (
        data.notice && <p className="notice">{data.notice}</p>
      )}
      {latest === null ? (
        <div className="empty">
          <p>
            No run recorded yet. Press <b>Run now</b>, or wait for the scheduler.
          </p>
        </div>
      ) : (
        <>
          <h2>
            Latest result <small>{when(latest.started)}</small>
          </h2>
          <ResultView run={latest} />
          <h2>
            History <small>{data.runs} runs</small>
          </h2>
          <History job={name} runs={data.history} />
        </>
      )}
      <h2>Settings</h2>
      <Facts values={settings} />
      <h4>args</h4>
      {Object.keys(args).length > 0 ? <Facts values={args} /> : <p className="muted">none</p>}
      <p className="muted">
        Edit <code>{data.cron_file}</code> to change these; the scheduler reads it on every tick.
      </p>
    </>
  );
}
