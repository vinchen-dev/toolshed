import { Contrast } from "lucide-react";
import { Button } from "@/components/ui/button";
import { type Look, macLook, setTheme, type Theme, useTheme } from "./theme";

/**
 * Each press shows the other look, and landing on the Mac's own look follows the Mac again, so no press is wasted.
 * It shares the theme with Settings › Appearance, so each shows what the other set.
 */
export function ThemeButton() {
  const theme = useTheme();
  const next = () => {
    const shown = theme === "system" ? macLook() : theme;
    const wanted: Look = shown === "dark" ? "light" : "dark";
    const chosen: Theme = wanted === macLook() ? "system" : wanted;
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
