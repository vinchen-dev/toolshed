import { Fragment, useEffect } from "react";
import { Link, useLocation } from "react-router";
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

function Flags({ flags }: { flags: Flag[] }) {
  if (flags.length === 0) return <p className="muted">no flags</p>;
  return (
    <div className="scroll">
      <table className="data">
        <tbody>
          <tr>
            <th>flag</th>
            <th>type</th>
            <th>default</th>
            <th>description</th>
          </tr>
          {flags.map((flag) => (
            <tr key={flag.option}>
              <td>
                <code>{flag.option}</code>
              </td>
              <td>{flag.kind}</td>
              <td>{flag.default}</td>
              <td>
                {flag.description}
                {flag.choices && (
                  <>
                    {" "}
                    <small>one of {flag.choices.join(", ")}</small>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Detail({ tool }: { tool: ToolDetail }) {
  const examples = tool.examples.join("\n");
  return (
    <details className="tool" id={`tool-${tool.name}`}>
      <summary>
        <b>{tool.name}</b>{" "}
        <span className="muted">
          {plural(tool.flags.length, "flag")}, {plural(tool.examples.length, "example")}
        </span>
      </summary>
      <p>{tool.description}</p>
      <Flags flags={tool.flags} />
      {tool.examples.length > 0 && (
        <div className="copyable">
          <h4>
            examples
            <CopyButton text={examples} />
          </h4>
          <pre>{examples}</pre>
        </div>
      )}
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
      <h1>
        Tools <small>{data.count}</small>
      </h1>
      <p className="muted">
        Every tool is also a CLI command and an MCP tool; the flags are its inputs. Tools sit in feature
        folders, and each feature is one MCP server that shed update registers. Click a name for its flags and
        examples.
      </p>
      {data.switched_off.length > 0 && (
        <p className="muted">
          Switched off on this machine: {data.switched_off.join(", ")}. Switch them on from the{" "}
          <Link to="/setup">Setup tab</Link>.
        </p>
      )}
      {data.features.map((feature) => (
        <Fragment key={feature.name}>
          <h2 id={`group-${feature.name}`}>
            {feature.name}{" "}
            <small>
              {feature.server} · shed mcp --group {feature.name} · {plural(feature.tools.length, "tool")}
            </small>
          </h2>
          <div className="scroll">
            <table className="data">
              <tbody>
                <tr>
                  <th>tool</th>
                  <th>what it does</th>
                  <th>example</th>
                </tr>
                {feature.tools.map((tool) => (
                  <tr key={tool.name}>
                    <td className="key">
                      <a href={`#tool-${tool.name}`} onClick={() => openTool(`tool-${tool.name}`, false)}>
                        {tool.name}
                      </a>
                    </td>
                    <td>{tool.summary}</td>
                    <td>{tool.example && <code>{tool.example}</code>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Fragment>
      ))}
      <h2 className="section">Details</h2>
      {data.tools.map((tool) => (
        <Detail key={tool.name} tool={tool} />
      ))}
    </>
  );
}
