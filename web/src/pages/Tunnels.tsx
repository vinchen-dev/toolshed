import { CircleX, LoaderCircle } from "lucide-react";
import type { FormEvent, ReactNode } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAction } from "../actions";
import type { ActionAnswer } from "../api";
import { NoticeLine, PageHeading, Pill } from "../kit";
import { CopyButton } from "../kit/ResultView";

interface Tunnel {
  id: string;
  target: string;
  label: string | null;
  state: "starting" | "running" | "unreachable" | "stopped" | "failed";
  public_url: string | null;
  since: string;
  health_unknown: boolean;
  error: string | null;
  last_error: string | null;
  slept: { for: string; from: string; until: string } | null;
  self: boolean;
}

export interface TunnelsData {
  install: string;
  install_error: string | null;
  tunnels: Tunnel[];
}

type Run = (address: string, fields?: URLSearchParams) => Promise<ActionAnswer>;

/** A one-button form posting to a tunnel action. */
function Act({
  address,
  run,
  label,
  title,
  primary = false,
}: {
  address: string;
  run: Run;
  label: string;
  title?: string;
  primary?: boolean;
}) {
  return (
    <form
      method="post"
      action={address}
      className="inline-flex"
      onSubmit={(event) => {
        event.preventDefault();
        void run(address);
      }}
    >
      <Button variant={primary ? "default" : "outline"} size="sm" type="submit" title={title}>
        {label}
      </Button>
    </form>
  );
}

function Install({ data, run }: { data: TunnelsData; run: Run }) {
  if (data.install === "installing") {
    return (
      <p className="mb-4 flex items-center gap-2 text-muted-foreground">
        <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
        <span>Installing cloudflared with Homebrew, this takes a minute...</span>
      </p>
    );
  }
  if (data.install === "missing") {
    return (
      <form
        method="post"
        action="/tunnels/install"
        className="mb-4 flex flex-wrap items-center gap-3 text-muted-foreground"
        onSubmit={(event) => {
          event.preventDefault();
          void run("/tunnels/install");
        }}
      >
        <span>cloudflared is not installed.</span>
        <Button size="sm" type="submit">
          Install with Homebrew
        </Button>
      </form>
    );
  }
  if (data.install === "failed" || data.install === "no-brew") {
    return (
      <Alert variant="destructive" className="mb-4 rounded-xl px-4 py-3">
        <CircleX aria-hidden="true" />
        <AlertDescription>
          {data.install === "failed" ? (
            <>cloudflared install failed: {data.install_error ?? ""}</>
          ) : (
            <>
              cloudflared is not installed and Homebrew is missing; install it from{" "}
              <a
                className="underline underline-offset-2"
                href="https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/"
              >
                Cloudflare
              </a>{" "}
              and reload.
            </>
          )}
        </AlertDescription>
      </Alert>
    );
  }
  return null;
}

/** The public URL cell and the status cell of one tunnel. */
function Cells({ t }: { t: Tunnel }): { publicUrl: ReactNode; status: ReactNode } {
  if ((t.state === "running" || t.state === "unreachable") && t.public_url) {
    const publicUrl = (
      <span className="flex items-center gap-2">
        <a href={t.public_url} target="_blank" rel="noopener" className="underline-offset-2 hover:underline">
          {t.public_url}
        </a>
        <CopyButton text={t.public_url} />
      </span>
    );
    if (t.state === "running") {
      const status = (
        <>
          <Pill kind="ok">running</Pill>{" "}
          <span className="text-muted-foreground">
            since {t.since}
            {t.health_unknown ? ", health check not answering" : ""}
          </span>
        </>
      );
      return { publicUrl, status };
    }
    const why = [`no Cloudflare connection since ${t.since}, cloudflared is reconnecting`];
    if (t.slept) {
      why.push(
        `Since it was last connected the Mac was asleep for ${t.slept.for}, between ${t.slept.from} and ` +
          `${t.slept.until}. After a long sleep Cloudflare may not take the tunnel back; restart it for a new URL.`,
      );
    }
    if (t.last_error) why.push(`cloudflared: ${t.last_error}`);
    const status = (
      <>
        <Pill kind="fail">unreachable</Pill>{" "}
        <span className="text-muted-foreground">
          {why.map((line, i) => (
            <span key={line}>
              {i > 0 && <br />}
              {line}
            </span>
          ))}
        </span>
      </>
    );
    return { publicUrl, status };
  }
  if (t.state === "starting") {
    const waiting = t.public_url
      ? "waiting for Cloudflare to accept the connection"
      : "waiting for cloudflared";
    return {
      publicUrl: <span className="text-muted-foreground">{waiting}...</span>,
      status: <Pill kind="running">starting</Pill>,
    };
  }
  if (t.state === "failed") {
    const status = (
      <>
        <Pill kind="fail">failed</Pill> <span className="text-muted-foreground">{t.error ?? ""}</span>
      </>
    );
    return { publicUrl: "-", status };
  }
  return { publicUrl: "-", status: <Pill kind="off">stopped</Pill> };
}

function Row({ t, run }: { t: Tunnel; run: Run }) {
  const { publicUrl, status } = Cells({ t });
  const action =
    t.state === "running" || t.state === "starting" || t.state === "unreachable" ? "stop" : "start";
  return (
    <TableRow>
      <TableCell className="whitespace-normal pl-4">
        {t.label && <div className="font-semibold">{t.label}</div>}
        <code className="rounded bg-muted px-1 font-mono text-xs">{t.target}</code>
        {t.self && (
          <>
            {" "}
            <span className="text-muted-foreground" title="anyone with the link can use this dashboard">
              (this dashboard, no login)
            </span>
          </>
        )}
      </TableCell>
      <TableCell>{publicUrl}</TableCell>
      <TableCell className="min-w-56 whitespace-normal">{status}</TableCell>
      <TableCell className="pr-4">
        <div className="flex flex-wrap gap-1.5">
          {t.state === "unreachable" && (
            <>
              <Act
                address={`/tunnels/${t.id}/restart`}
                run={run}
                label="restart"
                title="new quick tunnel, new URL"
                primary
              />{" "}
            </>
          )}
          <Act address={`/tunnels/${t.id}/${action}`} run={run} label={action} />
          <Act address={`/tunnels/${t.id}/remove`} run={run} label="remove" title="stop and forget" />
        </div>
      </TableCell>
    </TableRow>
  );
}

/** Cloudflare quick tunnels to local ports: add one, see whether each is up, copy its public URL. */
export function Tunnels({ data }: { data: TunnelsData }) {
  const { notice, run } = useAction();
  const add = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const fields = new URLSearchParams();
    for (const [name, value] of new FormData(form, submitter)) {
      if (typeof value === "string") fields.append(name, value);
    }
    void run("/tunnels", fields).then((answer) => {
      if (!answer.error) form.reset();
    });
  };
  return (
    <>
      <PageHeading
        title="Tunnels"
        subtitle="Cloudflare quick tunnels to local ports, on until you stop them"
      />
      <NoticeLine notice={notice} />
      <Install data={data} run={run} />
      <form method="post" action="/tunnels" className="mb-5 flex flex-wrap items-end gap-3" onSubmit={add}>
        <div className="flex w-72 max-w-full flex-col gap-1.5">
          <Label htmlFor="tunnel-target">Local URL</Label>
          <Input id="tunnel-target" name="target" placeholder="http://localhost:8000" required />
        </div>
        <div className="flex w-48 max-w-full flex-col gap-1.5">
          <Label htmlFor="tunnel-label">Label (optional)</Label>
          <Input id="tunnel-label" name="label" placeholder="dev" />
        </div>
        <div className="flex gap-2">
          <Button type="submit" name="start" value="1">
            Add and start
          </Button>
          <Button variant="outline" type="submit">
            Add
          </Button>
        </div>
      </form>
      {data.tunnels.length === 0 ? (
        <Card>
          <CardContent>
            <p className="text-muted-foreground">No tunnels yet. Add a local URL above.</p>
          </CardContent>
        </Card>
      ) : (
        <Card className="py-0">
          <Table className="text-[13.5px]">
            <TableHeader className="bg-muted/50">
              <TableRow>
                {["Local target", "Public URL", "Status", "Actions"].map((name) => (
                  <TableHead
                    key={name}
                    className="h-9 px-2 text-muted-foreground text-xs first:pl-4 last:pr-4"
                  >
                    {name}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.tunnels.map((t) => (
                <Row key={t.id} t={t} run={run} />
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  );
}
