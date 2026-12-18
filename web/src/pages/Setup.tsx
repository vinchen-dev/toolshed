import { type FormEvent, Fragment } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { useAction } from "../actions";
import type { ActionAnswer } from "../api";
import { NoticeLine, Pill, SectionCard } from "../kit";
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

/** What the This machine tab of Settings shows: the setup sections. */
export interface MachineData {
  sections: Section[];
}

/** What the Features tab of Settings shows: the switches, and the uninstall pop-up while one is offered. */
export interface FeaturesData {
  features: { on: number; rows: FeatureRow[]; problems: { name: string; label: string; detail: string }[] };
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
  "so Claude Code and Codex pick up the feature switches";
const FEATURES_NOTE =
  "a switch takes effect as you flip it; Claude Code and Codex pick it up when you press Set up this machine " +
  "on This machine";
const UNINSTALL_BODY =
  "Its tools, scheduled jobs and MCP server have stopped, and the rest stays installed, so switching it back on " +
  "brings everything back at once. Uninstall removes what it set up on this machine.";

const CODE = "rounded bg-muted px-1 font-mono text-xs";
/** The Features tab's address, where the uninstall pop-up returns. */
const FEATURES = "/settings/features";
/** Header cells of the setup tables: the titles come lower-case from the tools, shown with a capital. */
const HEAD = "h-9 px-3 text-muted-foreground text-xs first-letter:uppercase first:pl-4";
const BODY = "[&_td]:px-3 [&_td]:py-2 [&_td]:align-top [&_td:last-child]:pr-4";
/** A row tint for a state that needs the owner, so a problem stands out down the table. */
const TINT: Partial<Record<SetupState, string>> = { missing: "bg-fail-wash/40", attention: "bg-run-wash/40" };

/** Text in which words between backticks show as code. */
export function Ticked({ text }: { text: string }) {
  return (
    <>
      {text.split(/`([^`]+)`/).map((part, i) =>
        i % 2 ? (
          // biome-ignore lint/suspicious/noArrayIndexKey: the parts of one fixed string
          <code key={i} className={CODE}>
            {part}
          </code>
        ) : (
          // biome-ignore lint/suspicious/noArrayIndexKey: the parts of one fixed string
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </>
  );
}

function Fix({ fix }: { fix: string }) {
  if (!fix) return <span className="text-muted-foreground">-</span>;
  return (
    <span className="flex items-center gap-2">
      <code className={CODE}>{fix}</code>
      <CopyButton text={fix} />
    </span>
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

/** A feature's switch: it shows the data's state and posts the flip; a feature another one needs is locked on. */
function FeatureSwitch({ row, run }: { row: FeatureRow; run: Run }) {
  const action = row.on ? "off" : "on";
  return (
    <Switch
      checked={row.on}
      disabled={row.locked}
      aria-label={`Switch ${row.name} ${action}`}
      onCheckedChange={() =>
        void run("/setup/feature", new URLSearchParams({ name: row.name, state: action }))
      }
    />
  );
}

function Features({ data, run }: { data: FeaturesData; run: Run }) {
  const titles = ["on", "feature", "state", "tools", "what it is for", "needs", "fix"];
  return (
    <Table className="text-[13.5px]">
      <TableHeader className="bg-muted/50">
        <TableRow>
          {titles.map((title) => (
            <TableHead key={title} className={HEAD}>
              {title}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody className={BODY}>
        {data.features.rows.map((row) => (
          <TableRow key={row.name}>
            <TableCell className="pl-4">
              <FeatureSwitch row={row} run={run} />
            </TableCell>
            <TableHead scope="row" className="h-auto px-3 py-2 align-top font-semibold">
              {row.name}
            </TableHead>
            <TableCell>
              {row.on ? <Pill kind="ok">on</Pill> : <Pill kind="off">off</Pill>}
              {row.hints.map((hint) => (
                <span className="mt-1 block whitespace-normal text-muted-foreground text-xs" key={hint}>
                  <Ticked text={hint} />
                </span>
              ))}
            </TableCell>
            <TableCell className="text-right tabular-nums">{row.tools}</TableCell>
            <TableCell className="min-w-64 whitespace-normal">{row.description}</TableCell>
            <TableCell>
              {row.needs.length ? row.needs.join(", ") : <span className="text-muted-foreground">-</span>}
            </TableCell>
            <TableCell>
              <Fix fix={row.fix} />
            </TableCell>
          </TableRow>
        ))}
        {data.features.problems.map((problem) => (
          <TableRow className={TINT.attention} data-state="attention" key={problem.name}>
            <TableCell className="pl-4" />
            <TableHead scope="row" className="h-auto px-3 py-2 align-top font-semibold">
              {problem.name}
            </TableHead>
            <TableCell>
              <Pill kind="warn">{problem.label}</Pill>
            </TableCell>
            <TableCell colSpan={4} className="whitespace-normal">
              <Ticked text={problem.detail} />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function SectionTable({ section }: { section: Section }) {
  const titles = [section.name_title, section.state_title, ...section.columns, "fix"];
  return (
    <Table className="text-[13.5px]">
      <TableHeader className="bg-muted/50">
        <TableRow>
          {titles.map((title) => (
            <TableHead key={title} className={HEAD}>
              {title}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody className={BODY}>
        {section.rows.map((row) => (
          <TableRow key={row.name} data-state={row.state} className={cn(TINT[row.state])}>
            <TableHead scope="row" className="h-auto px-3 py-2 pl-4 align-top font-semibold">
              {row.name}
            </TableHead>
            <TableCell>
              <Pill kind={PILLS[row.state]}>{row.label}</Pill>
            </TableCell>
            {section.columns.map((column) => (
              <TableCell key={column} className="min-w-48 whitespace-normal">
                <Ticked text={row.cells[column] ?? ""} />
              </TableCell>
            ))}
            <TableCell>
              <Fix fix={row.fix} />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** The pop-up after a feature is switched off: what its uninstall would remove, as ticks kept across refreshes. */
function Uninstall({ popup, run }: { popup: Popup; run: Run }) {
  const navigate = useNavigate();
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) void navigate(FEATURES);
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <form
          method="post"
          action="/setup/uninstall"
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            const fields = fieldsOf(event);
            void run("/setup/uninstall", fields).then(() => navigate(FEATURES));
          }}
        >
          <input type="hidden" name="name" value={popup.name} />
          <DialogHeader className="pr-8">
            <DialogTitle>{popup.name} is off. Uninstall it too?</DialogTitle>
            <DialogDescription>{UNINSTALL_BODY}</DialogDescription>
          </DialogHeader>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 font-medium">What to remove</legend>
            {popup.boxes.map((box) => (
              <label
                className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 has-checked:bg-muted/50"
                key={box.kind}
              >
                <input
                  type="checkbox"
                  name="remove"
                  value={box.kind}
                  defaultChecked={box.checked}
                  className="mt-0.5 size-4 shrink-0 accent-primary"
                />
                <span className="flex flex-col gap-0.5">
                  <b className="font-medium">{box.label}</b>
                  <small className="text-muted-foreground text-xs">
                    <Ticked text={box.detail} />
                  </small>
                </span>
              </label>
            ))}
          </fieldset>
          <p className="text-muted-foreground">
            Uninstalling runs in Terminal, like Set up this machine. To use {popup.name} again afterwards,
            switch it on and press Set up this machine.
          </p>
          <DialogFooter>
            <Button asChild variant="outline">
              <Link to={FEATURES}>Keep it installed</Link>
            </Button>
            <Button type="submit">Uninstall in Terminal</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** The This machine tab of Settings: the setup button, the legend, and what this machine has installed and wired;
 * each problem names the command that fixes it. */
export function MachineTab({ data }: { data: MachineData }) {
  const { notice, run } = useAction();
  return (
    <>
      <NoticeLine notice={notice} />
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <form method="post" action="/setup/run" onSubmit={(event) => void run("/setup/run", fieldsOf(event))}>
          <Button type="submit">Set up this machine</Button>
        </form>
        <p className="min-w-0 flex-1 basis-80 text-muted-foreground">
          <Ticked text={BUTTON_NOTE} />
        </p>
      </div>
      <ul aria-label="Legend" className="mb-5 flex flex-wrap gap-x-5 gap-y-2 text-muted-foreground">
        {LEGEND.map(([state, label, meaning]) => (
          <li key={state} className="flex items-center gap-1.5">
            <Pill kind={PILLS[state]}>{label}</Pill> {meaning}
          </li>
        ))}
      </ul>
      {data.sections.map((section) => (
        <SectionCard
          key={section.title}
          title={<Ticked text={section.title} />}
          note={<Ticked text={section.note} />}
          flush={section.rows.length > 0}
        >
          {section.rows.length > 0 ? (
            <SectionTable section={section} />
          ) : (
            <p className="text-muted-foreground">
              <Ticked text={section.empty} />
            </p>
          )}
        </SectionCard>
      ))}
    </>
  );
}

/** The Features tab of Settings: a switch per feature, and the uninstall pop-up after one is switched off. */
export function FeaturesTab({ data }: { data: FeaturesData }) {
  const { notice, run } = useAction();
  return (
    <>
      <NoticeLine notice={notice} />
      <SectionCard
        title="Features"
        note={`${data.features.on} of ${data.features.rows.length} on · ${FEATURES_NOTE}`}
        flush
      >
        <Features data={data} run={run} />
      </SectionCard>
      {data.popup && <Uninstall popup={data.popup} run={run} />}
    </>
  );
}
