import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import { ChevronLeftIcon, ChevronsUpDownIcon, FolderKanbanIcon, InboxIcon, SearchIcon } from "lucide-react";
import type { ReactNode } from "react";

import { useEnvironment } from "@/entities/environment";
import { useInstanceAllowed } from "@/entities/session";
import { BranchSwitch } from "@/features/branch-switch";
import { GuideHint, GuideMenu } from "@/features/guide";
import { type InboxListOutput, inboxListOptions, projectListOptions } from "@/shared/api";
import { useCommandRegistry, useCommands } from "@/shared/lib/commands";
import { useStored } from "@/shared/lib/storage";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@datenstrecke/ui/components/command";
import { Kbd } from "@datenstrecke/ui/components/kbd";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
} from "@datenstrecke/ui/components/sidebar";

import { useDesktopCommands, useDesktopInbox } from "../model/desktop";
import { Breadcrumbs } from "./Breadcrumbs";
import { ACTIONS_ID } from "./HeaderActions";
import { PATH_ID, PathArrow } from "./HeaderPath";
import { HelpMenu } from "./HelpMenu";
import { type Entry, type Group, INSTANCE, PERSONAL, PROJECT, SETTINGS } from "./navigation";
import { UnsavedFlow } from "./UnsavedFlow";
import { UserMenu } from "./UserMenu";

const matches = (entry: Entry, path: string, project: string) => {
  const target = entry.to.replace("$project", project);
  const base = (entry.area ?? entry.to).replace("$project", project);
  const here = path.replace(/\/$/, "") || "/";
  if (entry.exact) return here === target || (target !== "/" && here.startsWith(`${target}/edit/`));
  return here === base || here.startsWith(`${base}/`);
};

function ProjectSwitch({ project }: { project: string }) {
  const { data } = useQuery(projectListOptions());
  const navigate = useNavigate();
  return (
    <Popover>
      <PopoverTrigger asChild>
        <SidebarMenuButton size="lg" tooltip={project || "datenstrecke"}>
          <img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" className="size-8 rounded-lg" />
          <span className="grid flex-1 text-left leading-tight">
            <span className="truncate font-extrabold">{project || "datenstrecke"}</span>
            <span className="truncate text-xs text-sidebar-foreground/75">
              {project ? t`Project` : t`All projects`}
            </span>
          </span>
          <ChevronsUpDownIcon className="ml-auto opacity-50" />
        </SidebarMenuButton>
      </PopoverTrigger>
      <PopoverContent className="w-64 p-0" align="start">
        <Command>
          <CommandInput placeholder={t`Find a project…`} />
          <CommandList>
            <CommandEmpty>
              <Trans>No project found</Trans>
            </CommandEmpty>
            <CommandGroup>
              {data?.projects.map(({ slug, description }) => (
                <CommandItem
                  key={slug}
                  value={`${slug} ${description}`}
                  onSelect={() =>
                    void navigate({ to: "/projects/$project/overview", params: { project: slug }, search: {} })
                  }
                >
                  <span className="truncate font-mono text-[0.8125rem]">{slug}</span>
                </CommandItem>
              ))}
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup>
              <CommandItem onSelect={() => void navigate({ to: "/" })}>
                <FolderKanbanIcon /> <Trans>All projects</Trans>
              </CommandItem>
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

/** What waits for the reader. A failure that somebody else looks after does not. */
const inboxWaiting = (inbox: InboxListOutput | undefined) =>
  inbox?.items.filter((item) => item.mine || !item.assignee).length ?? 0;

function Navigation({ groups, project }: { groups: Group[]; project: string }) {
  const { pathname } = useLocation();
  const allowed = useInstanceAllowed();
  const { data: inbox } = useQuery({
    ...inboxListOptions(),
    refetchInterval: 30_000,
    // The number in the Dock also counts while the window is hidden.
    refetchIntervalInBackground: Boolean(window.desktop),
  });
  const waiting = inboxWaiting(inbox);
  return groups.map((group, index) => (
    <SidebarGroup key={group.title ?? index}>
      {group.title && <SidebarGroupLabel>{group.title}</SidebarGroupLabel>}
      <SidebarGroupContent>
        <SidebarMenu>
          {group.entries
            .filter((entry) => !entry.scope || !allowed(entry.scope))
            .map((entry) => (
              <SidebarMenuItem key={entry.to}>
                <SidebarMenuButton asChild isActive={matches(entry, pathname, project)} tooltip={entry.title}>
                  <Link to={entry.to as "/"} params={{ project } as never}>
                    <entry.icon />
                    <span>{entry.title}</span>
                  </Link>
                </SidebarMenuButton>
                {entry.to === "/inbox" && waiting > 0 && <SidebarMenuBadge>{waiting}</SidebarMenuBadge>}
              </SidebarMenuItem>
            ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  ));
}

function NavigationCommands({ project }: { project: string }) {
  const navigate = useNavigate();
  const groups = [...(project ? [...PROJECT, ...SETTINGS] : []), ...INSTANCE, ...PERSONAL];
  const seen = new Set<string>();
  useCommands(
    groups
      .flatMap((group) => group.entries)
      .filter((entry) => !seen.has(entry.title) && seen.add(entry.title))
      .map((entry) => ({
        id: `go:${entry.to}`,
        title: entry.title,
        group: "Go to",
        keywords: entry.keywords ?? [],
        run: () => void navigate({ to: entry.to as "/", params: { project } as never }),
      })),
  );
  return null;
}

/** Sidebar, header and the place for a page. `children` are mounted once for the whole app. */
export function AppShell({ children }: { children: ReactNode }) {
  const { project = "" } = useParams({ strict: false }) as { project?: string };
  const { pathname } = useLocation();
  // A page that somebody looks at from afar, such as a report, has the whole screen.
  const { full = false } = useSearch({ strict: false }) as { full?: boolean };
  const { env } = useEnvironment();
  // The canvas needs the width, so its pages keep a state of their own, which starts collapsed.
  const canvas = project !== "" && /^\/projects\/[^/]+(\/edit\/.*)?\/?$/.test(pathname);
  const pages = useStored("sidebar", true);
  const editor = useStored("sidebar:canvas", false);
  const [open, setOpen] = canvas ? editor : pages;
  const settings = project !== "" && pathname.startsWith(`/projects/${project}/settings`);
  const { data: inbox } = useQuery(inboxListOptions());
  useDesktopCommands(() => setOpen(!open));
  useDesktopInbox(inbox && inboxWaiting(inbox));
  const page = [...(settings ? SETTINGS : project ? PROJECT : INSTANCE), ...PERSONAL]
    .flatMap((group) => group.entries)
    .find((entry) => matches(entry, pathname, project));
  return (
    <SidebarProvider
      open={open}
      onOpenChange={setOpen}
      className={cn(
        "mt-(--title-bar) h-[calc(100svh-var(--title-bar))] min-h-0 print:block print:h-auto",
        full && "*:data-[slot=sidebar]:hidden!",
      )}
    >
      <NavigationCommands project={project} />
      <UnsavedFlow />
      <Sidebar collapsible="icon" className="top-(--title-bar) h-[calc(100svh-var(--title-bar))] print:hidden">
        <SidebarHeader>
          <SidebarMenu className="gap-2">
            <SidebarMenuItem>
              <ProjectSwitch project={project} />
            </SidebarMenuItem>
            {/* The bar of the desktop app has it already. */}
            {!window.desktop?.titleBar && (
              <SidebarMenuItem>
                <SidebarMenuButton
                  variant="outline"
                  tooltip={t`Find`}
                  className="text-muted-foreground"
                  onClick={() => useCommandRegistry.getState().setOpen(true)}
                >
                  <SearchIcon />
                  <span className="flex-1">
                    <Trans>Find…</Trans>
                  </span>
                  <Kbd className="group-data-[collapsible=icon]:hidden">⌘K</Kbd>
                </SidebarMenuButton>
              </SidebarMenuItem>
            )}
          </SidebarMenu>
        </SidebarHeader>
        <SidebarContent>
          {settings && (
            <SidebarGroup className="pb-0">
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton asChild tooltip={t`Back to the project`}>
                    <Link to="/projects/$project" params={{ project }} search={{ env }}>
                      <ChevronLeftIcon />
                      <span className="font-bold">
                        <Trans>Settings</Trans>
                      </span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroup>
          )}
          <Navigation groups={settings ? SETTINGS : project ? PROJECT : INSTANCE} project={project} />
        </SidebarContent>
        <SidebarFooter>
          <SidebarMenu className="gap-2">
            {project && (
              <SidebarMenuItem>
                <SidebarMenuButton asChild tooltip={t`Inbox`}>
                  <Link to="/inbox">
                    <InboxIcon />
                    <span>
                      <Trans>Inbox</Trans>
                    </span>
                  </Link>
                </SidebarMenuButton>
                {inboxWaiting(inbox) > 0 && <SidebarMenuBadge>{inboxWaiting(inbox)}</SidebarMenuBadge>}
              </SidebarMenuItem>
            )}
            <GuideMenu />
            <HelpMenu page={page} project={project} />
            <UserMenu />
          </SidebarMenu>
        </SidebarFooter>
      </Sidebar>
      <SidebarInset className="min-w-0 overflow-hidden print:overflow-visible">
        {/* On a phone, the actions of a page get a line of their own. */}
        <header
          className={cn(
            "flex min-h-14 shrink-0 items-center gap-2 border-b bg-card px-4 has-data-wrap:flex-wrap has-data-wrap:py-2 max-md:flex-wrap max-md:py-2 print:hidden",
            full && "hidden",
          )}
        >
          <SidebarTrigger className="-ml-1" />
          {/* The path to what is open. The branch comes first, because it holds for every page of the project. It
              stays on one line, where long names get shorter. */}
          <div className="flex min-w-0 items-center gap-2 max-md:flex-1">
            {project && (
              <>
                <BranchSwitch />
                <PathArrow />
              </>
            )}
            <Breadcrumbs />
            <div id={PATH_ID} className="flex min-w-0 items-center gap-2 empty:hidden" />
          </div>
          <div
            id={ACTIONS_ID}
            className="ml-auto flex min-w-0 items-center gap-2 empty:hidden max-md:ml-0 max-md:w-full"
          />
        </header>
        <div className="min-h-0 flex-1 overflow-auto print:overflow-visible">
          <Outlet />
        </div>
        {!full && <GuideHint />}
      </SidebarInset>
      {children}
    </SidebarProvider>
  );
}
