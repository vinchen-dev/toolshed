import { Link } from "react-router";
import { Card, CardContent } from "@/components/ui/card";
import { DetailsLine, Fact, PageHeading, SectionCard, StatusPill, when } from "../kit";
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
      <PageHeading
        title={
          <>
            <Link to={`/jobs/${data.job}`} className="underline-offset-4 hover:underline">
              {data.job}
            </Link>{" "}
            <span className="font-medium text-muted-foreground text-sm">run {data.id}</span>
          </>
        }
      >
        <StatusPill latest={run} />
      </PageHeading>
      <DetailsLine label="Run details">
        <span>
          started <b className="font-semibold text-foreground">{when(run.started)}</b> (
          {ago(run.started, Date.now())})
        </span>
        <Fact label="took">{took(run.duration_ms)}</Fact>
        <span>
          tool <b className="font-semibold text-foreground">{run.tool}</b>
          {run.tool_version ? ` v${run.tool_version}` : ""}
        </span>
        {run.version && <Fact label="shed">v{run.version}</Fact>}
      </DetailsLine>
      <Card className="mb-5">
        <CardContent>
          <ResultView run={run} />
        </CardContent>
      </Card>
      <SectionCard title="Arguments">
        {Object.keys(run.args).length > 0 ? (
          <Facts values={run.args} />
        ) : (
          <p className="text-muted-foreground">none</p>
        )}
      </SectionCard>
    </>
  );
}
