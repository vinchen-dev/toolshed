import { Check, ChevronRight, CircleX, Copy } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { type Json, RenderData } from "./RenderData";

/** A run as its page shows it (src/shed/ui_data.py `record`). */
export interface RunData {
  job: string;
  tool: string;
  args: { [key: string]: Json };
  started: string;
  finished: string;
  duration_ms: number;
  ok: boolean;
  error: string | null;
  summary: string;
  result: Json;
  log: string[];
  version: string | null;
  tool_version: string | null;
  /** The CLI's text without Markdown. */
  text: string;
  /** The result as indented JSON. */
  json: string;
}

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="outline"
      size="xs"
      type="button"
      className="ml-auto font-normal"
      onClick={() => {
        void navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      }}
    >
      {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
      {copied ? "copied" : "copy"}
    </Button>
  );
}

/** A folded part of a run: a muted summary line with a turning chevron, then its text as preformatted lines. */
function Fold({
  open,
  label,
  children,
  text,
}: {
  open?: boolean;
  label: ReactNode;
  children?: ReactNode;
  text: string;
}) {
  return (
    <details open={open} className="group/fold">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 py-1 text-muted-foreground hover:text-foreground [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden="true"
          className="size-3.5 shrink-0 transition-transform group-open/fold:rotate-90"
        />
        {label}
        {children}
      </summary>
      <pre className="mt-1 mb-2 max-h-[480px] overflow-auto rounded-lg border bg-muted/40 p-3 font-mono text-xs leading-relaxed">
        {text}
      </pre>
    </details>
  );
}

/** A run's error, its result as facts and tables, then its CLI text, its log and its JSON, folded. */
export function ResultView({ run }: { run: RunData }) {
  const data = run.result;
  const structured =
    data !== null && typeof data === "object" && (Array.isArray(data) ? data : Object.keys(data)).length > 0;
  return (
    <div className="flex flex-col gap-2">
      {!run.ok && (
        <Alert
          variant="destructive"
          role="group"
          aria-label="Run error"
          className="mb-2 rounded-lg px-3.5 py-2.5"
        >
          <CircleX aria-hidden="true" />
          <AlertDescription>
            <strong className="font-semibold">Failed:</strong> {run.error}
          </AlertDescription>
        </Alert>
      )}
      {structured && (
        // biome-ignore lint/a11y/useSemanticElements: names the structured result for screen readers; it is not a form
        <div role="group" aria-label="Result" className="mb-2">
          <RenderData value={data} />
        </div>
      )}
      <div>
        {run.text && (
          <Fold open={!structured} label="Text output" text={run.text}>
            {" "}
            <small className="text-xs">as the CLI prints it</small>
            <CopyButton text={run.text} />
          </Fold>
        )}
        {run.log.length > 0 && (
          <Fold label="Tool log" text={run.log.join("\n")}>
            {" "}
            <small className="text-xs">{run.log.length} lines</small>
          </Fold>
        )}
        <Fold label="Result as JSON" text={run.json}>
          <CopyButton text={run.json} />
        </Fold>
      </div>
    </div>
  );
}
