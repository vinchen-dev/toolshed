import { useId } from "react";
import { Link } from "react-router";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { Embedded } from "../Embedded";
import { PageHeading, SectionCard, StatusContext } from "../kit";
import { setTheme, type Theme, useTheme } from "../theme";
import { Stopped } from "./Jobs";
import { type FeaturesData, FeaturesTab, type MachineData, MachineTab } from "./Setup";

export interface SettingsTab {
  key: string;
  label: string;
}

/** The Settings page's answer: its tabs and the key of the one on screen, beside that tab's own data. */
export interface SettingsData {
  tab: string;
  tabs: SettingsTab[];
}

interface ScheduledJob {
  name: string;
  tool: string;
  every: string;
  args: Record<string, unknown>;
  enabled: boolean;
  off_feature: string | null;
}

/** One card of a feature's tab: a tool's settings section as HTML, or the error that kept it from showing. */
interface ToolCard {
  tool: string;
  title: string;
  html?: string;
  error?: string;
}

/** What a feature's tab shows: a card per tool that ships settings, by tool name. */
interface FeatureData {
  tool_settings: ToolCard[];
}

/** What the Jobs tab shows: every job as cron.toml schedules it, and that file. */
interface JobsData {
  jobs: ScheduledJob[];
  cron_file: string;
}

const SUBTITLE = "How this machine and the shed are set up, and what each tool is told to do.";
const CODE = "rounded bg-muted px-1 font-mono text-foreground text-xs";
const THEMES: [Theme, string, string][] = [
  ["system", "Follow the Mac", "Light or dark, as the Mac is set."],
  ["light", "Light", "Always light."],
  ["dark", "Dark", "Always dark."],
];

/** The label of the tab on screen, which the trail ends with. */
export function tabLabel(data: SettingsData): string {
  return data.tabs.find((tab) => tab.key === data.tab)?.label ?? data.tab;
}

/** One grey bar of tab links that wraps at narrow widths; each tab is an address, so back and forward work. */
function TabBar({ tabs, shown }: { tabs: SettingsTab[]; shown: string }) {
  return (
    <nav
      aria-label="Settings tabs"
      className="mb-5 flex w-fit max-w-full flex-wrap gap-1 rounded-lg bg-muted p-1"
    >
      {tabs.map((tab) => {
        const current = tab.key === shown;
        return (
          <Link
            key={tab.key}
            to={`/settings/${tab.key}`}
            aria-current={current ? "page" : undefined}
            className={cn(
              "rounded-md px-3 py-1.5 font-medium text-muted-foreground text-sm outline-none transition-colors hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50",
              current && "bg-background text-foreground shadow-sm",
            )}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}

/** A job's arguments as `key=value` pairs: strings as they are, other values as JSON. */
function argsText(args: Record<string, unknown>): string {
  return Object.entries(args)
    .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join(" ");
}

/** The Jobs tab: every job's schedule, read-only, and the file that sets it. */
function JobsTab({ data }: { data: JobsData }) {
  const file = <code className={CODE}>{data.cron_file}</code>;
  if (data.jobs.length === 0) {
    return (
      <SectionCard title="Schedule">
        <p className="text-muted-foreground">No jobs yet. Add one to {file}.</p>
      </SectionCard>
    );
  }
  return (
    <SectionCard title="Schedule" flush>
      <Table className="text-[13.5px]">
        <TableHeader className="bg-muted/50">
          <TableRow>
            {["Job", "Tool", "Every", "Arguments", "State"].map((title) => (
              <TableHead key={title} className="h-9 px-3 text-muted-foreground text-xs first:pl-4">
                {title}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody className="[&_td:last-child]:pr-4 [&_td]:px-3 [&_td]:py-2 [&_td]:align-top">
          {data.jobs.map((job) => (
            <TableRow key={job.name}>
              <TableHead scope="row" className="h-auto px-3 py-2 pl-4 align-top font-semibold">
                <Link
                  to={`/jobs/${encodeURIComponent(job.name)}`}
                  className="underline-offset-2 hover:underline"
                >
                  {job.name}
                </Link>
              </TableHead>
              <TableCell>{job.tool}</TableCell>
              <TableCell className="tabular-nums">{job.every}</TableCell>
              <TableCell className="min-w-48 whitespace-normal font-mono text-xs">
                {argsText(job.args) || <span className="font-sans text-muted-foreground text-sm">none</span>}
              </TableCell>
              <TableCell>
                {job.off_feature || !job.enabled ? <Stopped offFeature={job.off_feature} /> : "enabled"}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="border-t px-4 py-3 text-muted-foreground">
        Edit {file} to change these; the scheduler reads it on every tick.
      </p>
    </SectionCard>
  );
}

/** A feature's tab: each tool's settings in its own card, which shows its own notice after a save. */
function FeatureTab({ tab, data }: { tab: string; data: FeatureData }) {
  return data.tool_settings.map((card) =>
    card.error !== undefined ? (
      <SectionCard key={card.tool} title={card.title} note="its settings could not be read">
        <pre className="overflow-auto rounded-lg border bg-muted p-3 font-mono text-xs">{card.error}</pre>
      </SectionCard>
    ) : (
      <SectionCard key={card.tool} title={card.title} note={`from ${card.tool}`}>
        <StatusContext value={null}>
          <Embedded key={`${tab}/${card.tool}`} head="" html={card.html ?? ""} />
        </StatusContext>
      </SectionCard>
    ),
  );
}

/** The Appearance tab: the theme as three selectable cards, shared with the theme button so each shows the other's choice. */
function AppearanceTab() {
  const theme = useTheme();
  const id = useId();
  return (
    <SectionCard title="Theme">
      <RadioGroup
        aria-label="Theme"
        value={theme}
        onValueChange={(value) => setTheme(value as Theme)}
        className="gap-3"
      >
        {THEMES.map(([value, label, detail]) => (
          <label
            key={value}
            htmlFor={`${id}-${value}`}
            className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 has-[[data-state=checked]]:border-primary"
          >
            <RadioGroupItem
              id={`${id}-${value}`}
              value={value}
              aria-labelledby={`${id}-${value}-label`}
              aria-describedby={`${id}-${value}-detail`}
              className="mt-0.5"
            />
            <span className="flex flex-col gap-1">
              <span id={`${id}-${value}-label`} className="font-medium leading-none">
                {label}
              </span>
              <span id={`${id}-${value}-detail`} className="text-muted-foreground">
                {detail}
              </span>
            </span>
          </label>
        ))}
      </RadioGroup>
      <p className="mt-5 text-muted-foreground">
        The theme button at the foot of the sidebar flips between light and dark, and always matches the
        choice here.
      </p>
    </SectionCard>
  );
}

function TabBody({ data }: { data: SettingsData }) {
  if (data.tab === "machine") return <MachineTab data={data as SettingsData & MachineData} />;
  if (data.tab === "features") return <FeaturesTab data={data as SettingsData & FeaturesData} />;
  if (data.tab === "jobs") return <JobsTab data={data as SettingsData & JobsData} />;
  if (data.tab === "appearance") return <AppearanceTab />;
  if ("tool_settings" in data) return <FeatureTab tab={data.tab} data={data as SettingsData & FeatureData} />;
  return null;
}

/** The Settings page: every setup and configuration screen as a tab, each at its own address. */
export function Settings({ data }: { data: SettingsData }) {
  return (
    <>
      <PageHeading title="Settings" subtitle={SUBTITLE} />
      <TabBar tabs={data.tabs} shown={data.tab} />
      <TabBody key={data.tab} data={data} />
    </>
  );
}
