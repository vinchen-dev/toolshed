import {
  Activity,
  ArrowRightLeft,
  Bot,
  Clock,
  FileText,
  LayoutDashboard,
  type LucideIcon,
  MessageSquare,
  Settings2,
  SquareCheck,
  Tag,
  Wrench,
} from "lucide-react";

/** Every icon the sidebar draws, by lucide name: the fixed pages', the group defaults, and those a tool may name. */
const ICONS: Record<string, LucideIcon> = {
  clock: Clock,
  wrench: Wrench,
  "arrow-right-left": ArrowRightLeft,
  "settings-2": Settings2,
  "layout-dashboard": LayoutDashboard,
  "file-text": FileText,
  activity: Activity,
  bot: Bot,
  tag: Tag,
  "message-square": MessageSquare,
  "square-check": SquareCheck,
};

/** The icon `name` names, or the `fallback` one when the app does not bundle that name; with the name shown. */
export function iconFor(name: string | undefined, fallback: string): { name: string; Icon: LucideIcon } {
  const shown = name && Object.hasOwn(ICONS, name) ? name : fallback;
  return { name: shown, Icon: ICONS[shown] ?? FileText };
}
