import { Link } from "react-router";
import { StatusPill, when } from "../kit";
import { Facts } from "../kit/RenderData";
import { ResultView, type RunData } from "../kit/ResultView";
import { ago, took } from "../time";

export interface RunPageData {
  job: string;
  id: string;
  record: RunData;
}

/** One recorded run: when, how long, the versions that produced it, its result and its arguments. */
export function Run({ data }: { data: RunPageData }) {
  const run = data.record;
  return (
    <>
      <h1>
        <Link to={`/jobs/${data.job}`}>{data.job}</Link> <small>run {data.id}</small>{" "}
        <StatusPill latest={run} />
      </h1>
      <div className="meta">
        <span>
          started <b>{when(run.started)}</b> ({ago(run.started, Date.now())})
        </span>
        <span>
          took <b>{took(run.duration_ms)}</b>
        </span>
        <span>
          tool <b>{run.tool}</b>
          {run.tool_version ? ` v${run.tool_version}` : ""}
        </span>
        {run.version && (
          <span>
            shed <b>v{run.version}</b>
          </span>
        )}
      </div>
      <ResultView run={run} />
      <h2>Arguments</h2>
      {Object.keys(run.args).length > 0 ? <Facts values={run.args} /> : <p className="muted">none</p>}
    </>
  );
}
