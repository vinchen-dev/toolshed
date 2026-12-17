import { type FormEvent, Fragment } from "react";
import { Link, useNavigate } from "react-router";
import { useAction } from "../actions";
import type { ActionAnswer } from "../api";
import { NoticeLine, Pill } from "../kit";
import { CopyButton } from "../kit/ResultView";

type SetupState = "ok" | "attention" | "missing" | "absent";

interface SetupRow {
  name: string;
  state: SetupState;
  label: string;
  cells: Record<string, string>;
  fix: string;
}

interface Section {
  title: string;
  note: string;
  empty: string;
  name_title: string;
  state_title: string;
  columns: string[];
  rows: SetupRow[];
}

interface FeatureRow {
  name: string;
  description: string;
  tools: number;
  needs: string[];
  on: boolean;
  locked: boolean;
  hints: string[];
  fix: string;
}

interface Popup {
  name: string;
  boxes: { kind: string; label: string; detail: string; checked: boolean }[];
}

export interface SetupData {
  features: { on: number; rows: FeatureRow[]; problems: { name: string; label: string; detail: string }[] };
  sections: Section[];
  popup: Popup | null;
}

type Run = (address: string, fields?: URLSearchParams) => Promise<ActionAnswer>;

const PILLS: Record<SetupState, string> = { ok: "ok", attention: "warn", missing: "fail", absent: "off" };
const LEGEND: [SetupState, string, string][] = [
  ["ok", "set up", "nothing to do"],
  ["attention", "attention", "works now, will not last"],
  ["missing", "missing", "run the fix"],
  ["absent", "not here", "not used on this machine"],
];
const BUTTON_NOTE =
  "opens Terminal and runs `uv run shed update`, the one sudo step if it is needed, then `shed start`, " +
  "so Claude Code and Codex pick up the switches below";
const FEATURES_NOTE =
  "a switch takes effect as you flip it; Claude Code and Codex pick it up when you press Set up this machine";
const UNINSTALL_BODY =
  "Its tools, scheduled jobs and MCP server have stopped, and the rest stays installed, so switching it back on " +
  "brings everything back at once. Uninstall removes what it set up on this machine.";

/** Text in which words between backticks show as code. */
export function Ticked({ text }: { text: string }) {
  return (
    <>
      {text.split(/`([^`]+)`/).map((part, i) =>
        // biome-ignore lint/suspicious/noArrayIndexKey: the parts of one fixed string
        i % 2 ? <code key={i}>{part}</code> : <Fragment key={i}>{part}</Fragment>,
      )}
    </>
  );
}

function Fix({ fix }: { fix: string }) {
  if (!fix) return <span className="muted">-</span>;
  return (
    <>
      <code>{fix}</code>
      <CopyButton text={fix} />
    </>
  );
}

/** A form's fields with the button that sent it, as the action reads them. */
function fieldsOf(event: FormEvent<HTMLFormElement>): URLSearchParams {
  event.preventDefault();
  const fields = new URLSearchParams();
  const submitter = (event.nativeEvent as SubmitEvent).submitter;
  for (const [name, value] of new FormData(event.currentTarget, submitter)) {
    if (typeof value === "string") fields.append(name, value);
  }
  return fields;
}

function Switch({ row, run }: { row: FeatureRow; run: Run }) {
  const action = row.on ? "off" : "on";
  return (
    <form
      method="post"
      action="/setup/feature"
      onSubmit={(event) => void run("/setup/feature", fieldsOf(event))}
    >
      <input type="hidden" name="name" value={row.name} />
      <button
        type="submit"
        className="switch"
        role="switch"
        aria-checked={row.on}
        aria-label={`Switch ${row.name} ${action}`}
        name="state"
        value={action}
        disabled={row.locked}
      />
    </form>
  );
}

function Features({ data, run }: { data: SetupData; run: Run }) {
  return (
    <div className="scroll">
      <table className="data">
        <tbody>
          <tr>
            <th>
              <span className="muted">on</span>
            </th>
            <th>feature</th>
            <th>state</th>
            <th>tools</th>
            <th>what it is for</th>
            <th>needs</th>
            <th>fix</th>
          </tr>
          {data.features.rows.map((row) => (
            <tr key={row.name}>
              <td>
                <Switch row={row} run={run} />
              </td>
              <td className="key">{row.name}</td>
              <td>
                {row.on ? <Pill kind="ok">on</Pill> : <Pill kind="off">off</Pill>}
                {row.hints.map((hint) => (
                  <span className="hint" key={hint}>
                    <Ticked text={hint} />
                  </span>
                ))}
              </td>
              <td className="num">{row.tools}</td>
              <td>{row.description}</td>
              <td>{row.needs.length ? row.needs.join(", ") : <span className="muted">-</span>}</td>
              <td>
                <Fix fix={row.fix} />
              </td>
            </tr>
          ))}
          {data.features.problems.map((problem) => (
            <tr className="attention" key={problem.name}>
              <td />
              <td className="key">{problem.name}</td>
              <td>
                <Pill kind="warn">{problem.label}</Pill>
              </td>
              <td colSpan={4}>
                <Ticked text={problem.detail} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SectionTable({ section }: { section: Section }) {
  if (section.rows.length === 0) {
    return (
      <div className="empty">
        <p>
          <Ticked text={section.empty} />
        </p>
      </div>
    );
  }
  const titles = [section.name_title, section.state_title, ...section.columns, "fix"];
  return (
    <div className="scroll">
      <table className="data">
        <tbody>
          <tr>
            {titles.map((title) => (
              <th key={title}>{title}</th>
            ))}
          </tr>
          {section.rows.map((row) => (
            <tr
              key={row.name}
              className={row.state === "attention" || row.state === "missing" ? row.state : undefined}
            >
              <td className="key">{row.name}</td>
              <td>
                <Pill kind={PILLS[row.state]}>{row.label}</Pill>
              </td>
              {section.columns.map((column) => (
                <td key={column}>
                  <Ticked text={row.cells[column] ?? ""} />
                </td>
              ))}
              <td>
                <Fix fix={row.fix} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Uninstall({ popup, run }: { popup: Popup; run: Run }) {
  const navigate = useNavigate();
  return (
    <>
      <div className="scrim" />
      <dialog open className="popup" aria-labelledby="uninstall-title" aria-describedby="uninstall-body">
        <form
          method="post"
          action="/setup/uninstall"
          onSubmit={(event) => {
            const fields = fieldsOf(event);
            void run("/setup/uninstall", fields).then(() => navigate("/setup"));
          }}
        >
          <input type="hidden" name="name" value={popup.name} />
          <h2 id="uninstall-title">{popup.name} is off. Uninstall it too?</h2>
          <p id="uninstall-body">{UNINSTALL_BODY}</p>
          <fieldset>
            <legend>What to remove</legend>
            {popup.boxes.map((box) => (
              <label className="piece" key={box.kind}>
                <input type="checkbox" name="remove" value={box.kind} defaultChecked={box.checked} />
                <span>
                  <b>{box.label}</b>
                  <small>
                    <Ticked text={box.detail} />
                  </small>
                </span>
              </label>
            ))}
          </fieldset>
          <p className="muted">
            Uninstalling runs in Terminal, like Set up this machine. To use {popup.name} again afterwards,
            switch it on and press Set up this machine.
          </p>
          <div className="actions">
            <Link className="button" to="/setup">
              Keep it installed
            </Link>
            <button className="primary" type="submit">
              Uninstall in Terminal
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

/** The Setup tab: what this machine has installed and wired, the feature switches, and the setup button. */
export function Setup({ data }: { data: SetupData }) {
  const { notice, run } = useAction();
  return (
    <>
      <h1>
        Setup{" "}
        <small>what this machine has installed and wired; each problem names the command that fixes it</small>
      </h1>
      <NoticeLine notice={notice} />
      <div className="meta">
        <form method="post" action="/setup/run" onSubmit={(event) => void run("/setup/run", fieldsOf(event))}>
          <button className="primary" type="submit">
            Set up this machine
          </button>
        </form>
        <span>
          <Ticked text={BUTTON_NOTE} />
        </span>
      </div>
      <div className="meta">
        {LEGEND.map(([state, label, meaning]) => (
          <span key={state}>
            <Pill kind={PILLS[state]}>{label}</Pill> {meaning}
          </span>
        ))}
      </div>
      <h2>
        Features{" "}
        <small>
          {data.features.on} of {data.features.rows.length} on · {FEATURES_NOTE}
        </small>
      </h2>
      <Features data={data} run={run} />
      {data.sections.map((section) => (
        <Fragment key={section.title}>
          <h2>
            <Ticked text={section.title} />{" "}
            <small>
              <Ticked text={section.note} />
            </small>
          </h2>
          <SectionTable section={section} />
        </Fragment>
      ))}
      {data.popup && <Uninstall popup={data.popup} run={run} />}
    </>
  );
}
