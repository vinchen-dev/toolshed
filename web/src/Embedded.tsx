import { useEffect, useLayoutEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { useAction } from "./actions";
import { NoticeLine } from "./kit";
import { tickCountdowns } from "./time";

/** A field being typed in, or a pop-up open, inside `root`: a refresh would wipe what the owner is doing. */
function busy(root: HTMLElement): boolean {
  if (root.querySelector("dialog[open]")) return true;
  const at = document.activeElement;
  return !!at && root.contains(at) && /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName);
}

/** Replace the HTML, keeping each fold open or closed as it was (by id, else by position). */
function apply(root: HTMLElement, html: string): void {
  const open = new Map<string, boolean>();
  root.querySelectorAll("details").forEach((d, i) => {
    open.set(d.id || String(i), d.open);
  });
  root.innerHTML = html;
  root.querySelectorAll("details").forEach((d, i) => {
    const was = open.get(d.id || String(i));
    if (was !== undefined) d.open = was;
  });
  tickCountdowns(root);
}

/** Open the fold a `#tool-<name>` address names. */
function openNamed(id: string): void {
  const el = document.getElementById(id);
  if (el instanceof HTMLDetailsElement) el.open = true;
}

/**
 * A page whose HTML the server still builds. Its links and GET forms move within the app, and its POST forms
 * go to the action's `/api/ui` address; the answer's notice or error shows once under the heading.
 */
export function Embedded({ head, html }: { head: string; html: string }) {
  const frame = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const pending = useRef<string | null>(null);
  const acted = useRef(false);
  const { notice, run } = useAction();
  const navigate = useNavigate();

  useLayoutEffect(() => {
    const root = body.current;
    if (!root) return;
    if (!acted.current && root.childElementCount > 0 && busy(root)) {
      pending.current = html;
      return;
    }
    acted.current = false;
    pending.current = null;
    apply(root, html);
    if (location.hash) openNamed(location.hash.slice(1));
  }, [html]);

  useEffect(() => {
    const root = frame.current;
    const inner = body.current;
    if (!root || !inner) return;
    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = (event.target as Element).closest("a[href]");
      if (!(link instanceof HTMLAnchorElement) || (link.target && link.target !== "_self")) return;
      const href = link.getAttribute("href") ?? "";
      if (href.startsWith("#")) {
        openNamed(href.slice(1));
        return;
      }
      const url = new URL(link.href);
      if (url.origin !== location.origin || /^\/(api|static)\//.test(url.pathname)) return;
      event.preventDefault();
      navigate(url.pathname + url.search + url.hash);
    };
    const onSubmit = (event: SubmitEvent) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      event.preventDefault();
      // getAttribute, because a field named "action" or "method" hides the form's own properties.
      const action = new URL(form.getAttribute("action") || location.pathname, location.href);
      const fields = new URLSearchParams();
      for (const [name, value] of new FormData(form, event.submitter)) {
        if (typeof value === "string") fields.append(name, value);
      }
      if ((form.getAttribute("method") || "get").toLowerCase() !== "post") {
        navigate(`${action.pathname}?${fields}`);
        return;
      }
      acted.current = true;
      void run(action.pathname, fields);
    };
    const onFocusOut = () => {
      setTimeout(() => {
        if (pending.current !== null && !busy(inner)) {
          apply(inner, pending.current);
          pending.current = null;
        }
      }, 0);
    };
    const tick = setInterval(() => tickCountdowns(inner), 1000);
    root.addEventListener("click", onClick);
    root.addEventListener("submit", onSubmit);
    root.addEventListener("focusout", onFocusOut);
    return () => {
      clearInterval(tick);
      root.removeEventListener("click", onClick);
      root.removeEventListener("submit", onSubmit);
      root.removeEventListener("focusout", onFocusOut);
    };
  }, [navigate, run]);

  return (
    <div ref={frame}>
      {/* biome-ignore lint/security/noDangerouslySetInnerHtml: the server builds this heading and escapes it */}
      {head && <div dangerouslySetInnerHTML={{ __html: head }} />}
      <NoticeLine notice={notice} />
      <div ref={body} />
    </div>
  );
}

declare global {
  interface Window {
    copyText: (button: HTMLElement) => void;
  }
}

/** The copy buttons in server-built HTML call this by name. */
window.copyText = (button: HTMLElement) => {
  const text =
    button.dataset.copy || button.closest("details, .copyable")?.querySelector("pre")?.textContent || "";
  void navigator.clipboard.writeText(text);
  button.textContent = "copied";
  setTimeout(() => {
    button.textContent = "copy";
  }, 1200);
};
