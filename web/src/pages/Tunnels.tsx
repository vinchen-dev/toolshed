import type { FormEvent, ReactNode } from "react";
import { useAction } from "../actions";
import type { ActionAnswer } from "../api";
import { NoticeLine, Pill } from "../kit";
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
      style={{ display: "inline" }}
      onSubmit={(event) => {
        event.preventDefault();
        void run(address);
      }}
    >
      <button className={primary ? "primary" : undefined} type="submit" title={title}>
        {label}
      </button>
    </form>
  );
}

function Install({ data, run }: { data: TunnelsData; run: Run }) {
  if (data.install === "installing") {
    return <p className="summary">Installing cloudflared with Homebrew, this takes a minute...</p>;
  }
  if (data.install === "missing") {
    return (
      <form
        method="post"
        action="/tunnels/install"
        className="meta"
        onSubmit={(event) => {
          event.preventDefault();
          void run("/tunnels/install");
        }}
      >
        <span>cloudflared is not installed.</span>
        <button className="primary" type="submit">
          Install with Homebrew
        </button>
      </form>
    );
  }
  if (data.install === "failed")
    return <p className="error">cloudflared install failed: {data.install_error ?? ""}</p>;
  if (data.install === "no-brew") {
    return (
      <p className="error">
        cloudflared is not installed and Homebrew is missing; install it from{" "}
        <a href="https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/">
          Cloudflare
        </a>{" "}
        and reload.
      </p>
    );
  }
  return null;
}

/** The public URL cell and the status cell of one tunnel. */
function Cells({ t }: { t: Tunnel }): { publicUrl: ReactNode; status: ReactNode } {
  if ((t.state === "running" || t.state === "unreachable") && t.public_url) {
    const publicUrl = (
      <>
        <a href={t.public_url} target="_blank" rel="noopener">
          {t.public_url}
        </a>
        <CopyButton text={t.public_url} />
      </>
    );
    if (t.state === "running") {
      const status = (
        <>
          <Pill kind="ok">running</Pill>{" "}
          <span className="muted">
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
        <span className="muted">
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
      publicUrl: <span className="muted">{waiting}...</span>,
      status: <Pill kind="running">starting</Pill>,
    };
  }
  if (t.state === "failed") {
    const status = (
      <>
        <Pill kind="fail">failed</Pill> <span className="muted">{t.error ?? ""}</span>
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
    <tr>
      <td>
        {t.label && (
          <>
            <b>{t.label}</b>
            <br />
          </>
        )}
        <code>{t.target}</code>
        {t.self && (
          <>
            {" "}
            <span className="muted" title="anyone with the link can use this dashboard">
              (this dashboard, no login)
            </span>
          </>
        )}
      </td>
      <td>{publicUrl}</td>
      <td>{status}</td>
      <td>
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
        <Act address={`/tunnels/${t.id}/${action}`} run={run} label={action} />{" "}
        <Act address={`/tunnels/${t.id}/remove`} run={run} label="remove" title="stop and forget" />
      </td>
    </tr>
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
      <h1>
        Tunnels <small>Cloudflare quick tunnels to local ports, on until you stop them</small>
      </h1>
      <NoticeLine notice={notice} />
      <Install data={data} run={run} />
      <form method="post" action="/tunnels" className="meta" onSubmit={add}>
        <input name="target" placeholder="http://localhost:8000" size={28} required />
        <input name="label" placeholder="label (optional)" size={18} />
        <button className="primary" type="submit" name="start" value="1">
          Add and start
        </button>
        <button type="submit">Add</button>
      </form>
      {data.tunnels.length === 0 ? (
        <div className="empty">
          <p>No tunnels yet. Add a local URL above.</p>
        </div>
      ) : (
        <div className="scroll">
          <table className="data">
            <tbody>
              <tr>
                <th>local target</th>
                <th>public URL</th>
                <th>status</th>
                <th>actions</th>
              </tr>
              {data.tunnels.map((t) => (
                <Row key={t.id} t={t} run={run} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
