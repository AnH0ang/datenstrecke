import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useNavigate } from "@tanstack/react-router";
import {
  BookOpenIcon,
  BugIcon,
  CircleQuestionMarkIcon,
  FileQuestionMarkIcon,
  KeyboardIcon,
  ListChecksIcon,
  MegaphoneIcon,
} from "lucide-react";

import { useInstanceAllowed } from "@/entities/session";
import { guideOffer, useDemoOpen } from "@/features/guide";
import { shortcutKeys, useCommandRegistry, useCommands } from "@/shared/lib/commands";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";
import { SidebarMenuButton, SidebarMenuItem } from "@/shared/ui/sidebar";

import type { Entry } from "./navigation";

const DOCS = "https://anh0ang.github.io/datenstrecke/";
const ISSUES = "https://github.com/AnH0ang/datenstrecke/issues";

/** The address of a page of the documentation, such as `build/checks`, or of its start page. */
const docsAddress = (page = "") => (page ? `${DOCS}${page}/` : DOCS);

const LINKS = [
  { id: "docs", title: t`Documentation`, to: docsAddress(), icon: BookOpenIcon, keywords: ["help", "manual", "guide"] },
  {
    id: "news",
    title: t`What's new`,
    to: docsAddress("reference/changelog"),
    icon: MegaphoneIcon,
    keywords: ["changelog", "release", "version"],
  },
  { id: "issue", title: t`Report a problem`, to: ISSUES, icon: BugIcon, keywords: ["bug", "issue", "feedback"] },
];

/**
 * Leads through the features: in a demo project of one's own, or in the project that is open for somebody who may not
 * create one. Undefined for whoever has neither.
 */
function useGuideStart(project: string): { title: string; run: () => void } | undefined {
  const navigate = useNavigate();
  const blocked = useInstanceAllowed()("project:create");
  const demo = useDemoOpen();
  if (!blocked) return { title: t`Guide through the demo project`, run: () => !demo.isPending && demo.mutate({}) };
  if (!project) return undefined;
  const run = () => {
    guideOffer(project);
    void navigate({ to: "/projects/$project/overview", params: { project }, search: { env: "prod" } });
  };
  return { title: t`Guide through this project`, run };
}

/** The ways to the guide and to the documentation, first the page about what is open. */
export function HelpMenu({ page, project }: { page: Entry | undefined; project: string }) {
  const guide = useGuideStart(project);
  const here = page?.docs ? { title: t`Help for ${page.title}`, to: docsAddress(page.docs) } : undefined;
  const open = (address: string) => window.open(address, "_blank", "noreferrer");
  useCommands([
    ...(guide
      ? [
          {
            id: "help:guide",
            group: t`Help`,
            keywords: ["tour", "features", "getting started", "anleitung", "hilfe"],
            ...guide,
          },
        ]
      : []),
    ...(here ? [{ id: "help:page", title: here.title, group: t`Help`, run: () => open(here.to) }] : []),
    ...LINKS.map(({ id, title, to, keywords }) => ({
      id: `help:${id}`,
      title,
      group: t`Help`,
      keywords,
      run: () => open(to),
    })),
  ]);
  return (
    <SidebarMenuItem>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <SidebarMenuButton tooltip={t`Help`}>
            <CircleQuestionMarkIcon />
            <span>
              <Trans>Help</Trans>
            </span>
          </SidebarMenuButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-64" align="start" side="top">
          {guide && (
            <>
              <DropdownMenuItem onSelect={guide.run}>
                <ListChecksIcon /> {guide.title}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
            </>
          )}
          {here && (
            <>
              <DropdownMenuItem asChild>
                <a href={here.to} target="_blank" rel="noreferrer">
                  <FileQuestionMarkIcon /> {here.title}
                </a>
              </DropdownMenuItem>
              <DropdownMenuSeparator />
            </>
          )}
          {LINKS.map(({ id, title, to, icon: Icon }) => (
            <DropdownMenuItem key={id} asChild>
              <a href={to} target="_blank" rel="noreferrer">
                <Icon /> {title}
              </a>
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => useCommandRegistry.getState().commands["shortcuts"]?.run()}>
            <KeyboardIcon /> <Trans>Keyboard shortcuts</Trans>
            <DropdownMenuShortcut>{shortcutKeys("?").join("")}</DropdownMenuShortcut>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem>
  );
}
