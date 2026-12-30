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

/** What the guide shows in a project: the parts of the churn example, or else the first ones that there are. */
export type Subjects = Partial<Record<"dataset" | "flow" | "model" | "report", string | undefined>>;

/** A page of the project, below its address. */
export type Place = { page: string; search?: Record<string, unknown> };

export type Step = {
  place: (subjects: Subjects) => Place;
  /** What it points at: the element with this `data-guide`. Without that element, the step shows at the edge. */
  target: string;
  title: string;
  text: string;
};

export type Chapter = {
  id: string;
  icon: LucideIcon;
  title: string;
  hint: string;
  /** Whether there is nothing to see before the first build. */
  built?: boolean;
  /** At most four: whoever clicks through more reads none of them. */
  steps: Step[];
};

/** Without what is missing, because an empty value in the address means something else than none. */
const search = (values: Record<string, unknown>) =>
  Object.fromEntries(Object.entries(values).filter(([, value]) => value !== undefined));

const detail = (list: string, name: string | undefined) => (name ? `/${list}/${encodeURIComponent(name)}` : `/${list}`);

export const CHAPTERS: Chapter[] = [
  {
    id: "flow",
    icon: WorkflowIcon,
    title: "Read a flow",
    hint: "Datasets, and what makes them",
    steps: [
      {
        // One flow alone is large enough to read.
        place: ({ flow }) => ({ page: "", search: search({ flow }) }),
        target: "canvas",
        title: "Data flows from card to card",
        text: "A flow is a chain of datasets. The round cards between them are transforms: each one reads datasets and writes new ones.",
      },
      {
        place: ({ flow, dataset }) => ({ page: "", search: search({ flow, node: dataset }) }),
        target: "inspector",
        title: "Click a card to see what it does",
        text: "Here are its settings, its columns, and the checks that it has to pass. On a branch, you edit them here too.",
      },
      {
        place: ({ flow }) => ({ page: "", search: search({ flow }) }),
        target: "build",
        title: "A build does only what is missing",
        text: "What has not changed since the last build stays as it is. You see the plan before anything runs.",
      },
    ],
  },
  {
    id: "data",
    icon: Table2Icon,
    title: "Look into the data",
    hint: "Rows, charts, lineage and SQL",
    built: true,
    steps: [
      {
        place: ({ dataset }) => ({ page: detail("datasets", dataset) }),
        target: "dataset-tabs",
        title: "Every dataset has a page",
        text: "Look at its rows, draw a chart, compare columns, or follow one of them back to where it comes from.",
      },
      {
        place: ({ dataset }) => ({ page: detail("datasets", dataset), search: { tab: "checks" } }),
        target: "dataset-checks",
        title: "Checks keep bad data out",
        text: "A new snapshot takes the place of the last one only when it passes. If it fails, everybody goes on with the good one.",
      },
      {
        place: ({ dataset }) => ({ page: "/query", search: search({ dataset }) }),
        target: "query",
        title: "Ask your own question in SQL",
        text: "Every dataset is a table here. An answer that you like becomes a chart, a report or a new step of the flow.",
      },
    ],
  },
  {
    id: "model",
    icon: BrainCircuitIcon,
    title: "Judge a model",
    hint: "How good it is, and why",
    built: true,
    steps: [
      {
        place: ({ model }) => ({ page: detail("models", model) }),
        target: "model-figures",
        title: "Every training is a version",
        text: "These are the measures of the current one. A new version is compared with it before it takes over.",
      },
      {
        place: ({ model }) => ({ page: detail("models", model) }),
        target: "model-tabs",
        title: "See why it decides as it does",
        text: "Evaluation has the curves and the threshold. Explanations tells which columns count. In What if, you make up a row and see its score.",
      },
    ],
  },
  {
    id: "report",
    icon: PresentationIcon,
    title: "Share the results",
    hint: "Reports for people who do not build",
    built: true,
    steps: [
      {
        place: ({ report }) => ({ page: detail("reports", report) }),
        target: "report",
        title: "A report is always up to date",
        text: "It reads the datasets of the last build. Send its link, show it on a screen, or let it go out by e-mail.",
      },
    ],
  },
  {
    id: "runs",
    icon: PlayIcon,
    title: "Follow what ran",
    hint: "Builds, steps and logs",
    built: true,
    steps: [
      {
        place: () => ({ page: "/runs" }),
        target: "runs",
        title: "Every build leaves a run",
        text: "Open one to see how long each step took, what it printed, and why it failed. A build can also wait here until somebody approves its data.",
      },
      {
        place: () => ({ page: "/checks" }),
        target: "checks",
        title: "All checks in one place",
        text: "What fails comes first. The history tells whether a value has crept up for weeks or jumped last night.",
      },
    ],
  },
  {
    id: "changes",
    icon: GitBranchIcon,
    title: "Change something safely",
    hint: "Branches, and how they reach prod",
    steps: [
      {
        place: () => ({ page: "" }),
        target: "branch",
        title: "Work on a branch of your own",
        text: "You are looking at prod, which nobody edits directly. A branch has its own data, so nothing that you try there touches prod.",
      },
      {
        place: () => ({ page: "/changes" }),
        target: "changes",
        title: "Publish it when it is right",
        text: "On a branch, this page compares the flow and the data with prod. If you like what you see, one click publishes it.",
      },
    ],
  },
  {
    id: "triggers",
    icon: CalendarClockIcon,
    title: "Let it run by itself",
    hint: "Schedules, events and messages",
    steps: [
      {
        place: () => ({ page: "/triggers" }),
        target: "triggers",
        title: "Triggers build without you",
        text: "On a schedule, when new data arrives, or when another system calls. Those of a new project are paused until you switch them on.",
      },
      {
        place: () => ({ page: "/settings/notifications" }),
        target: "notifications",
        title: "Hear about it when something breaks",
        text: "Send failed runs, failed checks and waiting approvals to Slack, Teams, Discord, e-mail or any web address.",
      },
    ],
  },
];

/** The chapter that somebody sees next: the first one after `id` that is open and not done, from the start again. */
export function chapterNext(id: string, done: string[], open: (chapter: Chapter) => boolean): Chapter | undefined {
  const at = CHAPTERS.findIndex((chapter) => chapter.id === id);
  return [...CHAPTERS.slice(at + 1), ...CHAPTERS.slice(0, Math.max(at, 0))].find(
    (chapter) => !done.includes(chapter.id) && open(chapter),
  );
}
