import { t } from "@lingui/core/macro";
import {
  BellIcon,
  BookOpenIcon,
  BookOpenTextIcon,
  BoxesIcon,
  Building2Icon,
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
  WaypointsIcon,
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
  /** The page of the documentation about it, as a path in `docs` without the ending. */
  docs?: string;
};
export type Group = { title?: string; entries: Entry[] };

const P = "/projects/$project";

/** Twelve destinations. Each object type has one list and one page. */
export const PROJECT: Group[] = [
  {
    entries: [
      {
        title: t`Overview`,
        to: `${P}/overview`,
        docs: "concepts/projects",
        icon: BookOpenTextIcon,
        keywords: ["readme", "start"],
      },
    ],
  },
  {
    title: t`Build`,
    entries: [
      { title: t`Flow`, to: P, docs: "build/edit-flows", icon: WorkflowIcon, exact: true },
      { title: t`Files`, to: `${P}/files`, docs: "concepts/projects", icon: FileCode2Icon },
      { title: t`Notebooks`, to: `${P}/notebooks`, docs: "build/notebooks", icon: BookOpenIcon },
      { title: t`Changes`, to: `${P}/changes`, docs: "operate/publish", icon: GitCompareArrowsIcon },
    ],
  },
  {
    title: t`Operate`,
    entries: [
      { title: t`Runs`, to: `${P}/runs`, docs: "operate/builds", icon: PlayIcon },
      { title: t`Triggers`, to: `${P}/triggers`, docs: "operate/triggers", icon: CalendarClockIcon },
      { title: t`Checks`, to: `${P}/checks`, docs: "build/checks", icon: CircleCheckBigIcon },
    ],
  },
  {
    title: t`Data`,
    entries: [
      { title: t`Datasets`, to: `${P}/datasets`, docs: "operate/datasets", icon: Table2Icon },
      { title: t`Query`, to: `${P}/query`, docs: "operate/explore-data", icon: DatabaseZapIcon },
      {
        title: t`Reports`,
        to: `${P}/reports`,
        docs: "operate/reports",
        icon: PresentationIcon,
        keywords: ["dashboard", "chart", "key figure"],
      },
      { title: t`Models`, to: `${P}/models`, docs: "models/versions", icon: BrainCircuitIcon },
    ],
  },
  {
    entries: [
      {
        title: t`Settings`,
        to: `${P}/settings/general`,
        docs: "concepts/projects",
        area: `${P}/settings`,
        icon: SettingsIcon,
      },
    ],
  },
];

export const SETTINGS: Group[] = [
  {
    entries: [
      { title: t`General`, to: `${P}/settings/general`, docs: "concepts/projects", icon: SettingsIcon },
      { title: t`Parameters`, to: `${P}/settings/parameters`, docs: "build/parameters", icon: SlidersHorizontalIcon },
      { title: t`Python environment`, to: `${P}/settings/python`, docs: "concepts/projects", icon: PackageIcon },
      { title: t`Connections`, to: `${P}/settings/connections`, docs: "manage/connections", icon: PlugIcon },
      { title: t`Assistant`, to: `${P}/settings/assistant`, docs: "build/assistant", icon: SparklesIcon },
      { title: t`Notifications`, to: `${P}/settings/notifications`, docs: "operate/notifications", icon: BellIcon },
      { title: t`Members`, to: `${P}/settings/members`, docs: "manage/members", icon: UsersIcon },
      { title: t`Branches`, to: `${P}/settings/branches`, docs: "concepts/environments", icon: GitBranchIcon },
      { title: t`Audit log`, to: `${P}/settings/audit`, docs: "manage/audit-log", icon: ScrollTextIcon },
    ],
  },
];

export const INSTANCE: Group[] = [
  {
    entries: [
      { title: t`Projects`, to: "/", docs: "quickstart", icon: FolderKanbanIcon, exact: true },
      { title: t`Inbox`, to: "/inbox", docs: "operate/approvals", icon: InboxIcon },
      {
        title: t`Organizations`,
        to: "/organizations",
        docs: "manage/organizations",
        icon: Building2Icon,
        keywords: ["team", "company", "usage", "limits", "members"],
      },
    ],
  },
  {
    title: t`Instance`,
    entries: [
      { title: t`Roles`, to: "/roles", docs: "reference/scopes", icon: ShieldIcon },
      { title: t`Access`, to: "/access", docs: "self-hosting/access", icon: UsersIcon, scope: "instance:admin" },
      {
        title: t`Shared connections`,
        to: "/connections",
        docs: "self-hosting/shared-connections",
        icon: WaypointsIcon,
        scope: "instance:admin",
        keywords: ["credentials", "secret", "database"],
      },
      { title: t`Pools`, to: "/pools", docs: "self-hosting/pools", icon: BoxesIcon },
      { title: t`System`, to: "/system", docs: "self-hosting/architecture", icon: ServerIcon, scope: "instance:admin" },
    ],
  },
];

/** The pages of the menu below the own name. */
export const PERSONAL: Group[] = [
  {
    entries: [
      {
        title: t`Account`,
        to: "/account",
        docs: "manage/account",
        icon: UserIcon,
        keywords: ["profile", "token", "password", "second factor"],
      },
      {
        title: t`Appearance`,
        to: "/appearance",
        docs: "manage/appearance",
        icon: PaletteIcon,
        keywords: ["theme", "dark mode", "color", "font", "language", "sprache", "idioma", "ngôn ngữ"],
      },
    ],
  },
];
