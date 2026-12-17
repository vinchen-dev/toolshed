import { Link } from "react-router";
import { useAction } from "../actions";
import { Countdown, NoticeLine, StatusPill, when } from "../kit";
import { ago, took } from "../time";

export interface LatestRun {
  started: string;
  duration_ms: number;
  ok: boolean;
  error: string | null;
  summary: string;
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
}

export interface JobsData {
  jobs: JobCard[];
  orphans: string[];
  cron_file: string;
  sample_config?: string;
}

/** The run-now button: the job starts on its own thread and its card shows it running. */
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
      <button className="primary" type="submit">
        Run now
      </button>
    </form>
  );
}

function Next({ job }: { job: JobCard }) {
  if (job.off_feature) {
    return (
      <>
        off: feature {job.off_feature} is off · <code>shed features on {job.off_feature}</code>
      </>
    );
  }
  if (!job.enabled) return <>disabled</>;
  return (
    <>
      next <Countdown due={job.next_due} />
    </>
  );
}

function Card({ job, run }: { job: JobCard; run: (address: string) => Promise<unknown> }) {
  const latest = job.latest;
  const last = latest
    ? `last ${ago(latest.started, Date.now())} (${took(latest.duration_ms)})`
    : "not run yet";
  return (
    <article className="card">
      <header>
        <Link className="name" to={`/jobs/${job.name}`}>
          {job.name}
        </Link>
        <StatusPill latest={latest} running={job.running} />
      </header>
      <div className="muted">
        {job.tool} · every {job.every}
        {job.view && (
          <>
            {" · "}
            <Link to={`/view/${job.name}`}>{job.view}</Link>
          </>
        )}
      </div>
      <p className="summary">{latest ? latest.summary : <span className="muted">no result yet</span>}</p>
      <footer>
        <span title={latest ? when(latest.started) : ""}>
          {last} · <Next job={job} />
        </span>
        <RunNow job={job.name} run={run} />
      </footer>
    </article>
  );
}

function NoJobs({ data }: { data: JobsData }) {
  return (
    <div className="empty">
      <h2 style={{ marginTop: 0 }}>No jobs yet</h2>
      <p>
        Add one <code>{"[jobs.<name>]"}</code> table per job to <code>{data.cron_file}</code>, for example:
      </p>
      <pre>{data.sample_config}</pre>
      <p>
        Any tool from the <Link to="/tools">catalog</Link> works; <code>args</code> are its flags in
        snake_case. The page picks the job up on its next refresh.
      </p>
    </div>
  );
}

/** The Jobs page: a card per job, with its last result, its next run and a run-now button. */
export function Jobs({ data }: { data: JobsData }) {
  const { notice, run } = useAction();
  return (
    <>
      <h1>
        Jobs <small>{data.jobs.length}</small>
      </h1>
      <NoticeLine notice={notice} />
      {data.jobs.length > 0 ? (
        <div className="cards">
          {data.jobs.map((job) => (
            <Card key={job.name} job={job} run={run} />
          ))}
        </div>
      ) : (
        <NoJobs data={data} />
      )}
      {data.orphans.length > 0 && (
        <p className="muted">runs kept for jobs no longer configured: {data.orphans.join(", ")}</p>
      )}
    </>
  );
}
