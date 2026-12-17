/**
 * Any tool's JSON result as facts, tables and sections, nothing tool-specific: the rules render_data in
 * src/shed/ui.py followed, so a result reads the same as before.
 */
import type { ReactNode } from "react";

export type Json = null | string | number | boolean | Json[] | { [key: string]: Json };

const ISO = /^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)(?:\.\d+)?(?:[+-]\d\d:\d\d|Z)?$/;
const TITLE_KEYS = ["name", "env", "id", "title", "label", "job", "kind"];

type Scalar = null | string | number | boolean;

function isScalar(value: Json): value is Scalar {
  return value === null || typeof value !== "object";
}

function isObject(value: Json): value is { [key: string]: Json } {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/** Scalar, or a list or object of scalars: things that fit in one table cell. */
function isSimple(value: Json): boolean {
  if (isScalar(value)) return true;
  return (Array.isArray(value) ? value : Object.values(value)).every(isScalar);
}

/** A number as Python's `{:g}` writes it: six significant digits, an exponent outside 1e-4 to 1e6. */
function general(x: number): string {
  if (Number.isInteger(x)) return String(x);
  const [mantissa, power] = x.toExponential(5).split("e");
  const exponent = Number(power);
  if (exponent < -4 || exponent >= 6) {
    const digits = mantissa.replace(/\.?0+$/, "");
    return `${digits}e${exponent < 0 ? "-" : "+"}${String(Math.abs(exponent)).padStart(2, "0")}`;
  }
  return x.toFixed(5 - exponent).replace(/\.?0+$/, "");
}

export function formatScalar(value: Scalar): string {
  if (value === null) return "-";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "number") return general(value);
  const at = ISO.exec(value);
  return at ? `${at[1]} ${at[2]}` : value;
}

function title(key: string): string {
  return key.replaceAll("_", " ");
}

function itemTitle(item: { [key: string]: Json }, index: number): string {
  for (const key of TITLE_KEYS) {
    const value = item[key];
    if (key in item && isScalar(value)) {
      const text = formatScalar(value);
      return key === "env" ? text.toUpperCase() : text;
    }
  }
  return `#${index + 1}`;
}

function Cell({ value }: { value: Json }): ReactNode {
  if (isScalar(value)) return formatScalar(value);
  if (isSimple(value)) {
    const joined = Array.isArray(value)
      ? value.map((v) => formatScalar(v as Scalar)).join(", ")
      : Object.entries(value)
          .map(([k, v]) => `${title(k)} ${formatScalar(v as Scalar)}`)
          .join(", ");
    return joined || <span className="muted">none</span>;
  }
  const text = JSON.stringify(value);
  return <code>{text.slice(0, 80) + (text.length > 80 ? "..." : "")}</code>;
}

export function Facts({ values }: { values: { [key: string]: Json } }) {
  return (
    <dl className="facts">
      {Object.entries(values).map(([key, value]) => (
        <div key={key}>
          <dt>{title(key)}</dt>
          <dd>
            <Cell value={value} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Table({ rows }: { rows: { [key: string]: Json }[] }) {
  const columns: string[] = [];
  for (const row of rows) for (const key of Object.keys(row)) if (!columns.includes(key)) columns.push(key);
  return (
    <div className="scroll">
      <table className="data">
        <tbody>
          <tr>
            {columns.map((column) => (
              <th key={column}>{title(column)}</th>
            ))}
          </tr>
          {rows.map((row, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: result rows have no id of their own
            <tr key={i}>
              {columns.map((column) => {
                const value = row[column] ?? null;
                return (
                  <td key={column} className={typeof value === "number" ? "num" : undefined}>
                    <Cell value={value} />
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RenderData({ value, depth = 0 }: { value: Json; depth?: number }): ReactNode {
  const Heading = depth === 0 ? "h3" : "h4";
  if (isScalar(value)) {
    return (
      <p>
        <Cell value={value} />
      </p>
    );
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <p className="muted">none</p>;
    if (value.every(isObject)) {
      const items = value as { [key: string]: Json }[];
      if (items.every((item) => Object.values(item).every(isSimple))) return <Table rows={items} />;
      return items.map((item, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: result items have no id of their own
        <section className="item" key={i}>
          <Heading>{itemTitle(item, i)}</Heading>
          <RenderData value={item} depth={depth + 1} />
        </section>
      ));
    }
    if (value.every(isScalar)) {
      return (
        <p>
          <Cell value={value} />
        </p>
      );
    }
    // biome-ignore lint/suspicious/noArrayIndexKey: result items have no id of their own
    return value.map((item, i) => <RenderData key={i} value={item} depth={depth + 1} />);
  }
  const entries = Object.entries(value);
  const simple = entries.filter(([, v]) => isSimple(v));
  const nested = entries.filter(([, v]) => !isSimple(v));
  return (
    <>
      {simple.length > 0 && <Facts values={Object.fromEntries(simple)} />}
      {nested.map(([key, item]) => (
        <div className="block" key={key}>
          <Heading>
            {title(key)}
            {Array.isArray(item) && (
              <>
                {" "}
                <small>{item.length}</small>
              </>
            )}
          </Heading>
          <RenderData value={item} depth={depth + 1} />
        </div>
      ))}
    </>
  );
}
