import changes from "@images/changes.png?w=2000&format=webp";
import checks from "@images/checks.png?w=2000&format=webp";
import model from "@images/model-evaluation.png?w=2000&format=webp";
import query from "@images/query-builder.png?w=2000&format=webp";
import report from "@images/report.png?w=2000&format=webp";
import triggers from "@images/triggers.png?w=2000&format=webp";
import source from "@images/web-service.png?w=2000&format=webp";
import {
  AlarmClockIcon,
  BrainCircuitIcon,
  ChartColumnIcon,
  CircleCheckBigIcon,
  DatabaseIcon,
  GitBranchIcon,
  type LucideIcon,
  WandSparklesIcon,
} from "lucide-react";

import { type Crop, PAGE } from "./crop";

type Stop = {
  title: string;
  text: string;
  icon: LucideIcon;
  /** The canvas draws data as a square in the color of its kind, and what works on data as a white circle. */
  color?: string;
  picture: string;
  alt: string;
  crop: Crop;
  links: { page: string; label: string }[];
};

/** What happens to data in datenstrecke, in this order. */
export const STOPS: Stop[] = [
  {
    title: "Bring in the data",
    text: "Read files from S3, Google Cloud Storage, Azure, SFTP or the web, and tables from a database, a warehouse or an Iceberg catalog. A branch can read from another place than production.",
    icon: DatabaseIcon,
    color: "var(--pop-lime)",
    picture: source,
    alt: "A dataset on the canvas, and beside it where its rows come from: a connection, an address, a method, and two parameters.",
    crop: { left: 0.27, top: 0.15, width: 0.73 },
    links: [
      { page: "manage/connections", label: "Connections" },
      { page: "reference/file-formats", label: "File formats" },
    ],
  },
  {
    title: "Shape it step by step",
    text: "Join, group and filter in a query builder that shows the rows after each step. Where a form isn't enough, write SQL or a Python function.",
    icon: WandSparklesIcon,
    picture: query,
    alt: "The query builder: three steps on the left, the new columns as expressions, and below them the rows after the selected step with a small chart for each column.",
    crop: { left: 0.037, top: 0, width: 0.963 },
    links: [
      { page: "build/transform-data", label: "Transform data" },
      { page: "build/python-steps", label: "Python steps" },
    ],
  },
  {
    title: "Stop bad data",
    text: "Say what has to be true, such as a unique key or a lowest number of rows. When a check fails, the last good result stays current, and nothing reads the bad one.",
    icon: CircleCheckBigIcon,
    picture: checks,
    alt: "The checks of a project with their results: an approval, a metric of a model, a unique key, no nulls, a rule and a row count.",
    crop: PAGE,
    links: [{ page: "build/checks", label: "Checks" }],
  },
  {
    title: "Train a model",
    text: "Let several algorithms compete, or use any estimator with the scikit-learn interface. See what the model gets wrong, what it looks at, and what a threshold costs you.",
    icon: BrainCircuitIcon,
    color: "var(--pop-pink)",
    picture: model,
    alt: "The evaluation of a model: a slider for the threshold with five metrics, the confusion matrix, the profit, a ROC curve, and precision against recall.",
    crop: PAGE,
    links: [
      { page: "models/train", label: "Train models" },
      { page: "models/explain", label: "Explain a model" },
      { page: "models/forecast", label: "Forecasts" },
    ],
  },
  {
    title: "See what a change does",
    text: "Every branch has an environment of its own. Before you publish it, you see the difference in the files and in the data, and what the next build of production will do.",
    icon: GitBranchIcon,
    picture: changes,
    alt: "The page for publishing a branch: one changed line of a query, the checks that passed, and the plan for production.",
    crop: PAGE,
    links: [
      { page: "operate/publish", label: "Publish a branch" },
      { page: "operate/compare-data", label: "Compare data" },
    ],
  },
  {
    title: "Let it run",
    text: "A trigger builds what is out of date: on a schedule, when data has changed, after another trigger, or when another system calls. A run survives a restart of its worker.",
    icon: AlarmClockIcon,
    picture: triggers,
    alt: "A list of triggers that start at a time, when a file changes, after another trigger, and when an address is called.",
    crop: PAGE,
    links: [{ page: "operate/triggers", label: "Triggers" }],
  },
  {
    title: "Show the result",
    text: "Put key figures, charts and tables on a page for people who never open a flow. They can filter it, watch it on a full screen, or get it by email.",
    icon: ChartColumnIcon,
    color: "var(--pop-orange)",
    picture: report,
    alt: "A report about bike trips in a city: two filters, four key figures, the trips of each week in three districts, and who rides.",
    crop: PAGE,
    links: [{ page: "operate/reports", label: "Reports" }],
  },
];
