/**
 * Any tool's JSON result as facts, tables and sections, nothing tool-specific: the rules render_data in
 * src/shed/ui.py followed, so a result reads the same as before.
 */
import type { ReactNode } from "react";
import {
  Table as DataTable,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { FRAME_HEAD, TableFrame } from ".";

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
    return joined || <span className="text-muted-foreground">none</span>;
  }
  const text = JSON.stringify(value);
  return (
    <code className="rounded bg-muted px-1 font-mono text-xs">
      {text.slice(0, 80) + (text.length > 80 ? "..." : "")}
    </code>
  );
}

export function Facts({ values }: { values: { [key: string]: Json } }) {
  return (
    <dl className="my-2 flex flex-wrap gap-x-6 gap-y-1">
      {Object.entries(values).map(([key, value]) => (
        <div key={key} className="flex min-w-0 gap-1.5">
          <dt className="shrink-0 text-muted-foreground">{title(key)}</dt>
          <dd className="min-w-0 font-medium tabular-nums wrap-anywhere">
            <Cell value={value} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Rows of simple values as a table that scrolls inside its frame, its header kept in view. */
function Rows({ rows }: { rows: { [key: string]: Json }[] }) {
  const columns: string[] = [];
  for (const row of rows) for (const key of Object.keys(row)) if (!columns.includes(key)) columns.push(key);
  return (
    <TableFrame>
      <DataTable className="text-[13px]">
        <TableHeader>
          <TableRow>
            {columns.map((column) => (
              <TableHead key={column} className={FRAME_HEAD}>
                {title(column)}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: result rows have no id of their own
            <TableRow key={i}>
              {columns.map((column) => {
                const value = row[column] ?? null;
                return (
                  <TableCell
                    key={column}
                    className={cn(
                      "px-3 py-1.5 align-top whitespace-normal",
                      typeof value === "number" && "text-right tabular-nums",
                    )}
                  >
                    <Cell value={value} />
                  </TableCell>
                );
              })}
            </TableRow>
          ))}
        </TableBody>
      </DataTable>
    </TableFrame>
  );
}

export function RenderData({ value, depth = 0 }: { value: Json; depth?: number }): ReactNode {
  const Heading = depth === 0 ? "h3" : "h4";
  const heading = depth === 0 ? "font-semibold text-sm" : "font-medium text-[13px]";
  if (isScalar(value)) {
    return (
      <p>
        <Cell value={value} />
      </p>
    );
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <p className="text-muted-foreground">none</p>;
    if (value.every(isObject)) {
      const items = value as { [key: string]: Json }[];
      if (items.every((item) => Object.values(item).every(isSimple))) return <Rows rows={items} />;
      return items.map((item, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: result items have no id of their own
        <article className="mt-2 mb-4 border-l-2 pl-3" key={i}>
          <Heading className={heading}>{itemTitle(item, i)}</Heading>
          <RenderData value={item} depth={depth + 1} />
        </article>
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
        <section className="mt-2 mb-4" key={key}>
          <Heading className={heading}>
            {title(key)}
            {Array.isArray(item) && (
              <>
                {" "}
                <small className="font-normal text-muted-foreground text-xs">{item.length}</small>
              </>
            )}
          </Heading>
          <RenderData value={item} depth={depth + 1} />
        </section>
      ))}
    </>
  );
}
