import { Link } from "react-router";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";
import type { Shell } from "./api";
import { iconFor } from "./icons";
import { Pill } from "./kit";
import { ThemeButton } from "./ThemeButton";

interface NavLink {
  to: string;
  label: string;
  icon?: string;
  fallback: string;
  count?: number;
}

/** Whether a link is the page on screen: itself, the tool page a tab belongs to, or the Jobs list for a job. */
export function marked(href: string, here: string, current: string | undefined): boolean {
  if (href === here || (current && href === `/page/${current}`)) return true;
  return href === "/" ? here.startsWith("/jobs/") : here.startsWith(`${href}/`);
}

function groups(shell: Shell | undefined): [string, NavLink[]][] {
  const icons = shell?.icons ?? {};
  const linked = (entries: Record<string, string>, prefix: string, fallback: string): NavLink[] =>
    Object.entries(entries).map(([key, label]) => {
      const to = `${prefix}${key}`;
      return { to, label, icon: icons[to], fallback };
    });
  return [
    [
      "Overview",
      [
        { to: "/", label: "Jobs", fallback: "clock", count: shell?.strip?.jobs },
        { to: "/tools", label: "Tools", fallback: "wrench" },
        { to: "/tunnels", label: "Tunnels", fallback: "arrow-right-left" },
      ],
    ],
    ["Views", linked(shell?.views ?? {}, "/view/", "layout-dashboard")],
    ["Pages", linked(shell?.pages ?? {}, "/page/", "file-text")],
  ];
}

/** The Settings link at the sidebar's foot, marked on every Settings tab. */
function SettingsLink({ here }: { here: string }) {
  const { setOpenMobile } = useSidebar();
  const { name, Icon } = iconFor("settings", "settings");
  const active = marked("/settings", here, undefined);
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton asChild isActive={active} className="text-sm">
          <Link
            to="/settings"
            aria-current={active ? "page" : undefined}
            onClick={() => setOpenMobile(false)}
          >
            <Icon data-icon={name} aria-hidden="true" />
            <span>Settings</span>
          </Link>
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}

/** The left sidebar: the house mark and version, every page grouped, then Settings, the scheduler and the theme
 * button at its foot. */
export function AppSidebar({ shell, here, current }: { shell?: Shell; here: string; current?: string }) {
  const { setOpenMobile } = useSidebar();
  return (
    <Sidebar>
      <SidebarHeader className="h-14 flex-row items-center gap-2 border-b px-4">
        <Link
          to="/"
          className="flex shrink-0 items-center gap-2 whitespace-nowrap rounded-md font-semibold text-sm tracking-tight"
          onClick={() => setOpenMobile(false)}
        >
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" className="size-5" aria-hidden="true">
            <path d="M4 14 16 4l12 10v14H4z" fill="#b45309" />
            <path d="M12 28V18h8v10" fill="#fde68a" />
            <path d="M2 15 16 3l14 12" fill="none" stroke="#78350f" strokeWidth="3" />
          </svg>
          tool-shed
        </Link>
        <span
          id="version"
          title="shed version"
          className="min-w-0 truncate rounded-full border px-2 text-muted-foreground text-xs tabular-nums"
        >
          {shell ? `v${shell.version}` : ""}
        </span>
      </SidebarHeader>
      <SidebarContent>
        <nav aria-label="Main" className="flex flex-col">
          {groups(shell)
            .filter(([, links]) => links.length > 0)
            .map(([name, links]) => (
              <SidebarGroup key={name} role="group" aria-labelledby={`group-${name}`}>
                <SidebarGroupLabel id={`group-${name}`} className="font-medium text-xs">
                  {name}
                </SidebarGroupLabel>
                <SidebarGroupContent>
                  <SidebarMenu>
                    {links.map((link) => {
                      const { name: icon, Icon } = iconFor(link.icon, link.fallback);
                      const active = marked(link.to, here, current);
                      return (
                        <SidebarMenuItem key={link.to}>
                          <SidebarMenuButton asChild isActive={active} className="text-sm">
                            <Link
                              to={link.to}
                              aria-current={active ? "page" : undefined}
                              onClick={() => setOpenMobile(false)}
                            >
                              <Icon data-icon={icon} aria-hidden="true" />
                              <span>{link.label}</span>
                            </Link>
                          </SidebarMenuButton>
                          {link.count !== undefined && <SidebarMenuBadge>{link.count}</SidebarMenuBadge>}
                        </SidebarMenuItem>
                      );
                    })}
                  </SidebarMenu>
                </SidebarGroupContent>
              </SidebarGroup>
            ))}
        </nav>
      </SidebarContent>
      <SidebarFooter className="gap-2 border-t p-2 pb-3">
        <SettingsLink here={here} />
        <div className="flex items-center justify-between px-2">
          {shell && (
            <Pill kind={shell.scheduler ? "ok" : "off"}>{`scheduler ${shell.scheduler ? "on" : "off"}`}</Pill>
          )}
          <ThemeButton />
        </div>
      </SidebarFooter>
    </Sidebar>
  );
}
