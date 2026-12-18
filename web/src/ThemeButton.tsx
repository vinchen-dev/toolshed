import { Contrast } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";

type Look = "light" | "dark";
type Theme = "system" | Look;

/** The look the Mac asks for, which the page shows while it follows the Mac. */
function macLook(): Look {
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/**
 * Each press shows the other look, and landing on the Mac's own look follows the Mac again, so no press is wasted.
 * The choice is remembered the way the entry's boot script reads it.
 */
export function ThemeButton() {
  const [theme, setTheme] = useState<Theme>(() => {
    const set = document.documentElement.dataset.theme;
    return set === "light" || set === "dark" ? set : "system";
  });
  const next = () => {
    const shown = theme === "system" ? macLook() : theme;
    const wanted: Look = shown === "dark" ? "light" : "dark";
    const chosen: Theme = wanted === macLook() ? "system" : wanted;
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
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label="Switch theme"
      title={`Theme: ${theme}`}
      onClick={next}
      className="text-muted-foreground hover:text-foreground"
    >
      <Contrast aria-hidden="true" />
    </Button>
  );
}
