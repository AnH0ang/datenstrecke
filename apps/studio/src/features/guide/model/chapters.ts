import { t } from "@lingui/core/macro";
import {
  BrainCircuitIcon,
  CalendarClockIcon,
  GitBranchIcon,
  type LucideIcon,
  PlayIcon,
  PresentationIcon,
  Table2Icon,
  WorkflowIcon,
} from "lucide-react";

import type { Built, Subjects } from "./parts";

/** A page of the project, below its address. */
export type Place = { page: string; search?: Record<string, unknown> };

/** The drawings that stand in for a page without data. */
export type Picture = "rows" | "checks" | "query" | "figures" | "reasons" | "report";

export type Step = {
  place: (subjects: Subjects) => Place;
  /** What it points at: the element with this `data-guide`. */
  target: string;
  /** Whether that is a whole pane, which has no room for a line around it. */
  pane?: boolean;
  title: string;
  text: string;
  /** What the page needs before there is something to see, and the picture that shows until then. */
  needs?: { built: keyof Built; picture: Picture };
};

export type Chapter = {
  id: string;
  icon: LucideIcon;
  title: string;
  hint: string;
  /** At most four: whoever clicks through more reads none of them. */
  steps: Step[];
};

/** Without what is missing, because an empty value in the address means something else than none. */
const search = (values: Record<string, unknown>) =>
  Object.fromEntries(Object.entries(values).filter(([, value]) => value !== undefined));

const detail = (list: string, name: string | undefined) => (name ? `/${list}/${encodeURIComponent(name)}` : `/${list}`);

/** The parts in the order of a first visit. The run comes early, because the first build is going on by then. */
export const CHAPTERS: Chapter[] = [
  {
    id: "flow",
    icon: WorkflowIcon,
    title: t`Read a flow`,
    hint: t`Datasets, and what makes them`,
    steps: [
      {
        // One flow alone is large enough to read.
        place: ({ flow }) => ({ page: "", search: search({ flow }) }),
        target: "canvas",
        pane: true,
        title: t`Data flows from card to card`,
        text: t`A flow is a chain of datasets. The round cards between them are transforms: each one reads datasets and writes new ones.`,
      },
      {
        place: ({ flow, dataset }) => ({ page: "", search: search({ flow, node: dataset }) }),
        target: "inspector",
        pane: true,
        title: t`Click a card to see what it does`,
        text: t`You see its settings, its columns, and the checks that it has to pass. On a branch, you edit them there too.`,
      },
      {
        place: ({ flow }) => ({ page: "", search: search({ flow }) }),
        target: "build",
        title: t`A build does only what is missing`,
        text: t`What has not changed since the last build stays as it is. You see the plan before anything runs.`,
      },
    ],
  },
  {
    id: "runs",
    icon: PlayIcon,
    title: t`Follow what ran`,
    hint: t`Builds, steps and logs`,
    steps: [
      {
        place: () => ({ page: "/runs" }),
        target: "runs",
        title: t`Every build leaves a run`,
        text: t`Open one to see how long each step took, what it printed, and why it failed. A build can also wait here until somebody approves its data.`,
      },
    ],
  },
  {
    id: "data",
    icon: Table2Icon,
    title: t`Look into the data`,
    hint: t`Rows, charts, lineage and SQL`,
    steps: [
      {
        place: ({ dataset }) => ({ page: detail("datasets", dataset) }),
        target: "dataset-tabs",
        needs: { built: "dataset", picture: "rows" },
        title: t`Every dataset has a page`,
        text: t`Look at its rows, draw a chart, compare columns, or follow one of them back to where it comes from.`,
      },
      {
        place: ({ dataset }) => ({ page: detail("datasets", dataset), search: { tab: "checks" } }),
        target: "dataset-checks",
        needs: { built: "dataset", picture: "checks" },
        title: t`Checks keep bad data out`,
        text: t`A new snapshot takes the place of the last one only when it passes. If it fails, everybody goes on with the good one.`,
      },
      {
        place: () => ({ page: "/checks" }),
        target: "checks",
        needs: { built: "dataset", picture: "checks" },
        title: t`All checks in one place`,
        text: t`What fails comes first. The history tells whether a value has crept up for weeks or jumped last night.`,
      },
      {
        place: ({ dataset }) => ({ page: "/query", search: search({ dataset }) }),
        target: "query",
        needs: { built: "dataset", picture: "query" },
        title: t`Ask your own question in SQL`,
        text: t`Every dataset is a table here. An answer that you like becomes a chart, a report or a new step of the flow.`,
      },
    ],
  },
  {
    id: "model",
    icon: BrainCircuitIcon,
    title: t`Judge a model`,
    hint: t`How good it is, and why`,
    steps: [
      {
        place: ({ model }) => ({ page: detail("models", model) }),
        target: "model-figures",
        needs: { built: "model", picture: "figures" },
        title: t`Every training is a version`,
        text: t`These are the measures of the current one. A new version is compared with it before it takes over.`,
      },
      {
        place: ({ model }) => ({ page: detail("models", model) }),
        target: "model-tabs",
        needs: { built: "model", picture: "reasons" },
        title: t`See why it decides as it does`,
        text: t`Evaluation has the curves and the threshold. Explanations tells which columns count. In What if, you make up a row and see its score.`,
      },
    ],
  },
  {
    id: "report",
    icon: PresentationIcon,
    title: t`Share the results`,
    hint: t`Reports for people who do not build`,
    steps: [
      {
        place: ({ report }) => ({ page: detail("reports", report) }),
        target: "report",
        needs: { built: "report", picture: "report" },
        title: t`A report is always up to date`,
        text: t`It reads the datasets of the last build. Send its link, show it on a screen, or let it go out by e-mail.`,
      },
    ],
  },
  {
    id: "changes",
    icon: GitBranchIcon,
    title: t`Change something safely`,
    hint: t`Branches, and how they reach prod`,
    steps: [
      {
        place: () => ({ page: "" }),
        target: "branch",
        title: t`Work on a branch of your own`,
        text: t`You are looking at prod, which nobody edits directly. A branch has its own data, so nothing that you try there touches prod.`,
      },
      {
        place: () => ({ page: "/changes" }),
        target: "changes",
        title: t`Publish it when it is right`,
        text: t`On a branch, this page compares the flow and the data with prod. If you like what you see, one click publishes it.`,
      },
    ],
  },
  {
    id: "triggers",
    icon: CalendarClockIcon,
    title: t`Let it run by itself`,
    hint: t`Schedules, events and messages`,
    steps: [
      {
        place: () => ({ page: "/triggers" }),
        target: "triggers",
        title: t`Triggers build without you`,
        text: t`On a schedule, when new data arrives, or when another system calls. Those of a new project are paused until you switch them on.`,
      },
      {
        place: () => ({ page: "/settings/notifications" }),
        target: "notifications",
        title: t`Hear about it when something breaks`,
        text: t`Send failed runs, failed checks and waiting approvals to Slack, Teams, Discord, e-mail or any web address.`,
      },
    ],
  },
];

/** One step with the part that it belongs to, and its place in there. */
export type Stop = { chapter: Chapter; step: Step; at: number };

/** The whole guide as one way, which `Next` follows from any step to the last one. */
export const STOPS: Stop[] = CHAPTERS.flatMap((chapter) => chapter.steps.map((step, at) => ({ chapter, step, at })));

/** Where somebody goes on: at the first part that they have not seen, or at the start again. */
export const stopNext = (done: string[]): Stop =>
  (STOPS.find(({ chapter }) => !done.includes(chapter.id)) ?? STOPS[0]) as Stop;
