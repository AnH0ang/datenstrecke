import {
  BellIcon,
  BookOpenIcon,
  BookOpenTextIcon,
  BoxesIcon,
  BrainCircuitIcon,
  CalendarClockIcon,
  CircleCheckBigIcon,
  DatabaseZapIcon,
  FileCode2Icon,
  FolderKanbanIcon,
  GitBranchIcon,
  GitCompareArrowsIcon,
  InboxIcon,
  type LucideIcon,
  PackageIcon,
  PaletteIcon,
  PlayIcon,
  PlugIcon,
  PresentationIcon,
  ScrollTextIcon,
  ServerIcon,
  SettingsIcon,
  ShieldIcon,
  SlidersHorizontalIcon,
  SparklesIcon,
  Table2Icon,
  UserIcon,
  UsersIcon,
  WorkflowIcon,
} from "lucide-react";

export type Entry = {
  title: string;
  to: string;
  /** The entry is active on every page below this address, instead of below its own. */
  area?: string;
  icon: LucideIcon;
  exact?: boolean;
  scope?: string;
  /** What else somebody types into the command bar to get there. */
  keywords?: string[];
};
export type Group = { title?: string; entries: Entry[] };

const P = "/projects/$project";

/** Twelve destinations. Each object type has one list and one page. */
export const PROJECT: Group[] = [
  { entries: [{ title: "Overview", to: `${P}/overview`, icon: BookOpenTextIcon, keywords: ["readme", "start"] }] },
  {
    title: "Build",
    entries: [
      { title: "Flow", to: P, icon: WorkflowIcon, exact: true },
      { title: "Files", to: `${P}/files`, icon: FileCode2Icon },
      { title: "Notebooks", to: `${P}/notebooks`, icon: BookOpenIcon },
      { title: "Changes", to: `${P}/changes`, icon: GitCompareArrowsIcon },
    ],
  },
  {
    title: "Operate",
    entries: [
      { title: "Runs", to: `${P}/runs`, icon: PlayIcon },
      { title: "Triggers", to: `${P}/triggers`, icon: CalendarClockIcon },
      { title: "Checks", to: `${P}/checks`, icon: CircleCheckBigIcon },
    ],
  },
  {
    title: "Data",
    entries: [
      { title: "Datasets", to: `${P}/datasets`, icon: Table2Icon },
      { title: "Query", to: `${P}/query`, icon: DatabaseZapIcon },
      {
        title: "Reports",
        to: `${P}/reports`,
        icon: PresentationIcon,
        keywords: ["dashboard", "chart", "key figure"],
      },
      { title: "Models", to: `${P}/models`, icon: BrainCircuitIcon },
    ],
  },
  { entries: [{ title: "Settings", to: `${P}/settings/general`, area: `${P}/settings`, icon: SettingsIcon }] },
];

export const SETTINGS: Group[] = [
  {
    entries: [
      { title: "General", to: `${P}/settings/general`, icon: SettingsIcon },
      { title: "Parameters", to: `${P}/settings/parameters`, icon: SlidersHorizontalIcon },
      { title: "Python environment", to: `${P}/settings/python`, icon: PackageIcon },
      { title: "Connections", to: `${P}/settings/connections`, icon: PlugIcon },
      { title: "Assistant", to: `${P}/settings/assistant`, icon: SparklesIcon },
      { title: "Notifications", to: `${P}/settings/notifications`, icon: BellIcon },
      { title: "Members", to: `${P}/settings/members`, icon: UsersIcon },
      { title: "Branches", to: `${P}/settings/branches`, icon: GitBranchIcon },
      { title: "Audit log", to: `${P}/settings/audit`, icon: ScrollTextIcon },
    ],
  },
];

export const INSTANCE: Group[] = [
  {
    entries: [
      { title: "Projects", to: "/", icon: FolderKanbanIcon, exact: true },
      { title: "Inbox", to: "/inbox", icon: InboxIcon },
    ],
  },
  {
    title: "Instance",
    entries: [
      { title: "Roles", to: "/roles", icon: ShieldIcon },
      { title: "Access", to: "/access", icon: UsersIcon, scope: "instance:admin" },
      { title: "Pools", to: "/pools", icon: BoxesIcon },
      { title: "System", to: "/system", icon: ServerIcon, scope: "instance:admin" },
    ],
  },
];

/** The pages of the menu below the own name. */
export const PERSONAL: Group[] = [
  {
    entries: [
      { title: "Account", to: "/account", icon: UserIcon, keywords: ["profile", "token"] },
      { title: "Appearance", to: "/appearance", icon: PaletteIcon, keywords: ["theme", "dark mode", "color", "font"] },
    ],
  },
];
