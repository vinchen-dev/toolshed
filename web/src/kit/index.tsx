/** The pieces every page of the dashboard is drawn with, matching the classes in styles.css. */
import { useEffect, useState } from "react";
import { epochSeconds, untilText } from "../time";

export function Pill({ kind, children }: { kind: string; children: string }) {
  return <span className={`pill ${kind}`}>{children}</span>;
}

/** A run's state: running, never run, ok or failed. */
export function StatusPill({
  latest,
  running = false,
}: {
  latest: { ok: boolean } | null;
  running?: boolean;
}) {
  if (running) return <Pill kind="running">running</Pill>;
  if (latest === null) return <Pill kind="never">never run</Pill>;
  return latest.ok ? <Pill kind="ok">ok</Pill> : <Pill kind="fail">failed</Pill>;
}

/** A recorded time as the server wrote it, to the second: "2026-12-17 09:30:00". */
export function when(iso: string | null): string {
  return iso ? iso.slice(0, 19).replace("T", " ") : "-";
}

/** Ticks every second: "in 4 min 12 s", or "due now". */
export function Countdown({ due }: { due: string | null }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  if (due === null) return <>due now</>;
  const at = epochSeconds(due);
  return (
    <span className="countdown" data-due={at}>
      {untilText(Math.round(at - now / 1000))}
    </span>
  );
}

export interface Notice {
  text: string;
  error: boolean;
}

/** What an action answered, shown once: a notice, or an error in red. */
export function NoticeLine({ notice }: { notice: Notice | null }) {
  return notice ? <p className={notice.error ? "error" : "summary"}>{notice.text}</p> : null;
}
