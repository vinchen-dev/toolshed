import { useSyncExternalStore } from "react";

export type Look = "light" | "dark";
export type Theme = "system" | Look;

/** The window event a theme change sends, so every control that shows the theme redraws at once. */
const CHANGED = "shed-theme";

/** The look the Mac asks for, which the page shows while it follows the Mac. */
export function macLook(): Look {
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** The theme in force: the one the entry's boot script or the last choice set on the page. */
function current(): Theme {
  const set = document.documentElement.dataset.theme;
  return set === "light" || set === "dark" ? set : "system";
}

/** Show a theme now and remember it the way the entry's boot script reads it. */
export function setTheme(theme: Theme): void {
  if (theme === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
  try {
    if (theme === "system") localStorage.removeItem("shed-theme");
    else localStorage.setItem("shed-theme", theme);
  } catch {
    // A browser without storage keeps the choice for this page only.
  }
  window.dispatchEvent(new Event(CHANGED));
}

function subscribe(changed: () => void): () => void {
  window.addEventListener(CHANGED, changed);
  return () => window.removeEventListener(CHANGED, changed);
}

/** The theme in force, redrawn whenever any control changes it. */
export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, current);
}
