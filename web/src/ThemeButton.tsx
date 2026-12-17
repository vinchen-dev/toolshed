import { useState } from "react";

const ORDER = ["system", "light", "dark"] as const;
type Theme = (typeof ORDER)[number];

/** Cycles system, light and dark, and remembers the choice the way the entry's boot script reads it. */
export function ThemeButton() {
  const [theme, setTheme] = useState<Theme>(() => {
    const set = document.documentElement.dataset.theme;
    return set === "light" || set === "dark" ? set : "system";
  });
  const next = () => {
    const chosen = ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
    if (chosen === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = chosen;
    try {
      if (chosen === "system") localStorage.removeItem("shed-theme");
      else localStorage.setItem("shed-theme", chosen);
    } catch {
      // A browser without storage keeps the choice for this page only.
    }
    setTheme(chosen);
  };
  return (
    <button
      className="theme"
      type="button"
      aria-label="Switch theme"
      title={`Theme: ${theme}`}
      onClick={next}
    >
      <svg
        viewBox="0 0 16 16"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        aria-hidden="true"
      >
        <circle cx="8" cy="8" r="6" />
        <path d="M8 2a6 6 0 0 1 0 12z" fill="currentColor" stroke="none" />
      </svg>
    </button>
  );
}
