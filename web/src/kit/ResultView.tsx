import { useState } from "react";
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
    <button
      className="copy"
      type="button"
      onClick={() => {
        void navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      }}
    >
      {copied ? "copied" : "copy"}
    </button>
  );
}

/** A run's error, its result as facts and tables, then its CLI text, its log and its JSON, folded. */
export function ResultView({ run }: { run: RunData }) {
  const data = run.result;
  const structured =
    data !== null && typeof data === "object" && (Array.isArray(data) ? data : Object.keys(data)).length > 0;
  return (
    <>
      {!run.ok && (
        <div className="error">
          <strong>Failed:</strong> {run.error}
        </div>
      )}
      {structured && (
        <div className="result">
          <RenderData value={data} />
        </div>
      )}
      {run.text && (
        <details open={!structured}>
          <summary>
            Text output <small>as the CLI prints it</small>
            <CopyButton text={run.text} />
          </summary>
          <pre>{run.text}</pre>
        </details>
      )}
      {run.log.length > 0 && (
        <details>
          <summary>
            Tool log <small>{run.log.length} lines</small>
          </summary>
          <pre>{run.log.join("\n")}</pre>
        </details>
      )}
      <details>
        <summary>
          Result as JSON
          <CopyButton text={run.json} />
        </summary>
        <pre>{run.json}</pre>
      </details>
    </>
  );
}
