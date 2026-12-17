import type { Health, SetupStripData } from "./api";
import { Countdown } from "./kit";
import { ago, took } from "./time";

/** One line under the nav: whether anything is failing, then the stats behind that answer. */
export function Strip({ health }: { health: Health }) {
  if (health.jobs === 0) {
    return (
      <div id="strip" className="strip off">
        <span className="dot" />
        <b>{health.headline}</b>
      </div>
    );
  }
  const last = health.last_run;
  return (
    <div id="strip" className={`strip ${health.state}`}>
      <span className="dot" />
      <b>{health.headline}</b>
      <span>{`${health.jobs} job${health.jobs !== 1 ? "s" : ""}`}</span>
      {last && <span>{`last run ${ago(last.started, Date.now())} (${took(last.duration_ms)})`}</span>}
      {health.next_due && (
        <span>
          next <Countdown due={health.next_due} />
        </span>
      )}
    </div>
  );
}

/** The Setup tab's line under the nav: what is missing or needs attention, then how many checks pass. */
export function SetupStrip({ strip }: { strip: SetupStripData }) {
  return (
    <div id="strip" className={`strip ${strip.state}`}>
      <span className="dot" />
      <b>{strip.headline}</b>
      {strip.stats.map((stat) => (
        <span key={stat}>{stat}</span>
      ))}
    </div>
  );
}
