import { ChevronRight } from "lucide-react";
import { useEffect } from "react";
import { Link, useLocation } from "react-router";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Count, FRAME_HEAD, PageHeading, SectionCard, TableFrame } from "../kit";
import { CopyButton } from "../kit/ResultView";

interface Flag {
  option: string;
  kind: string;
  default: string;
  description: string;
  choices: string[] | null;
}

interface ToolDetail {
  name: string;
  description: string;
  examples: string[];
  flags: Flag[];
}

interface Feature {
  name: string;
  server: string;
  tools: { name: string; summary: string; example: string | null }[];
}

export interface ToolsData {
  count: number;
  switched_off: string[];
  features: Feature[];
  tools: ToolDetail[];
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n !== 1 ? "s" : ""}`;
}

/** Open the fold a `#tool-<name>` address names, and bring it into view. */
function openTool(id: string, scroll: boolean): void {
  const el = document.getElementById(id);
  if (!(el instanceof HTMLDetailsElement)) return;
  el.open = true;
  if (scroll) el.scrollIntoView();
}

const CODE = "rounded bg-muted px-1 font-mono text-xs";

function Flags({ flags }: { flags: Flag[] }) {
  if (flags.length === 0) return <p className="my-2 text-muted-foreground">no flags</p>;
  return (
    <TableFrame>
      <Table className="text-[13px]">
        <TableHeader>
          <TableRow>
            {["Flag", "Type", "Default", "Description"].map((name) => (
              <TableHead key={name} className={FRAME_HEAD}>
                {name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody className="[&_td]:px-3 [&_td]:py-1.5 [&_td]:align-top">
          {flags.map((flag) => (
            <TableRow key={flag.option}>
              <TableCell>
                <code className={CODE}>{flag.option}</code>
              </TableCell>
              <TableCell>{flag.kind}</TableCell>
              <TableCell>{flag.default}</TableCell>
              <TableCell className="min-w-64 whitespace-normal">
                {flag.description}
                {flag.choices && (
                  <>
                    {" "}
                    <small className="text-muted-foreground text-xs">one of {flag.choices.join(", ")}</small>
                  </>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableFrame>
  );
}

function Detail({ tool }: { tool: ToolDetail }) {
  const examples = tool.examples.join("\n");
  const caption = `examples-${tool.name}`;
  return (
    <details
      className="group/tool scroll-mt-20 rounded-xl bg-card px-4 py-2.5 ring-1 ring-foreground/10 open:ring-foreground/20 target:ring-2 target:ring-ring/40"
      id={`tool-${tool.name}`}
    >
      <summary className="flex cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden="true"
          className="size-3.5 shrink-0 text-muted-foreground transition-transform group-open/tool:rotate-90"
        />
        <b className="font-semibold">{tool.name}</b>{" "}
        <span className="text-muted-foreground">
          {plural(tool.flags.length, "flag")}, {plural(tool.examples.length, "example")}
        </span>
      </summary>
      <div className="pt-2 pb-1">
        <p>{tool.description}</p>
        <Flags flags={tool.flags} />
        {tool.examples.length > 0 && (
          <figure aria-labelledby={caption} className="mt-3">
            <figcaption className="mb-1 flex items-center gap-2 font-medium text-muted-foreground text-xs">
              <span id={caption}>examples</span>
              <CopyButton text={examples} />
            </figcaption>
            <pre className="overflow-auto rounded-lg border bg-muted/40 p-3 font-mono text-xs leading-relaxed">
              {examples}
            </pre>
          </figure>
        )}
      </div>
    </details>
  );
}

/** The catalogue: each switched-on feature's tools with its MCP server, then every tool's flags and examples. */
export function Tools({ data }: { data: ToolsData }) {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) openTool(hash.slice(1), true);
  }, [hash]);
  return (
    <>
      <PageHeading title="Tools" subtitle={<Intro />}>
        <Count n={data.count} />
      </PageHeading>
      {data.switched_off.length > 0 && (
        <p className="mb-5 text-muted-foreground">
          Switched off on this machine: {data.switched_off.join(", ")}. Switch them on in{" "}
          <Link to="/settings/features" className="text-foreground underline underline-offset-2">
            Settings › Features
          </Link>
          .
        </p>
      )}
      {data.features.map((feature) => (
        <SectionCard
          key={feature.name}
          headingId={`group-${feature.name}`}
          title={feature.name}
          note={`${feature.server} · shed mcp --group ${feature.name} · ${plural(feature.tools.length, "tool")}`}
          flush
        >
          <Table className="text-[13.5px]">
            <TableHeader className="bg-muted/50">
              <TableRow>
                {["Tool", "What it does", "Example"].map((name) => (
                  <TableHead key={name} className="h-9 px-3 text-muted-foreground text-xs first:pl-4">
                    {name}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody className="[&_td]:px-3 [&_td]:py-2 [&_td:last-child]:pr-4">
              {feature.tools.map((tool) => (
                <TableRow key={tool.name}>
                  <TableHead scope="row" className="h-auto px-3 py-2 pl-4 font-medium">
                    <a
                      href={`#tool-${tool.name}`}
                      onClick={() => openTool(`tool-${tool.name}`, false)}
                      className="underline-offset-2 hover:underline"
                    >
                      {tool.name}
                    </a>
                  </TableHead>
                  <TableCell className="min-w-72 whitespace-normal">{tool.summary}</TableCell>
                  <TableCell>{tool.example && <code className={CODE}>{tool.example}</code>}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </SectionCard>
      ))}
      <h2 className="mt-8 mb-3 font-semibold text-[15px]">Details</h2>
      <div className="flex flex-col gap-2">
        {data.tools.map((tool) => (
          <Detail key={tool.name} tool={tool} />
        ))}
      </div>
    </>
  );
}

function Intro() {
  return (
    <>
      Every tool is also a CLI command and an MCP tool; the flags are its inputs. Tools sit in feature
      folders, and each feature is one MCP server that shed update registers. Click a name for its flags and
      examples.
    </>
  );
}
