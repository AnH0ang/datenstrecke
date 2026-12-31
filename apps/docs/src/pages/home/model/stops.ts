import changes from "@images/changes.png?w=2000&format=webp";
import changesDark from "@images/changes-dark.png?w=2000&format=webp";
import checks from "@images/checks.png?w=2000&format=webp";
import checksDark from "@images/checks-dark.png?w=2000&format=webp";
import model from "@images/model-evaluation.png?w=2000&format=webp";
import modelDark from "@images/model-evaluation-dark.png?w=2000&format=webp";
import query from "@images/query-builder.png?w=2000&format=webp";
import queryDark from "@images/query-builder-dark.png?w=2000&format=webp";
import report from "@images/report.png?w=2000&format=webp";
import reportDark from "@images/report-dark.png?w=2000&format=webp";
import triggers from "@images/triggers.png?w=2000&format=webp";
import triggersDark from "@images/triggers-dark.png?w=2000&format=webp";
import source from "@images/web-service.png?w=2000&format=webp";
import sourceDark from "@images/web-service-dark.png?w=2000&format=webp";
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

import { type Crop, PAGE, type Picture } from "./picture";

type Stop = {
  title: string;
  text: string;
  icon: LucideIcon;
  /** The canvas draws data as a square in the color of its kind, and what works on data as a white circle. */
  color?: string;
  picture: Picture;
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
    picture: { light: source, dark: sourceDark },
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
    picture: { light: query, dark: queryDark },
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
    picture: { light: checks, dark: checksDark },
    alt: "The checks of a project with their results: an approval, a metric of a model, a unique key, no nulls, a rule and a row count.",
    crop: PAGE,
    links: [{ page: "build/checks", label: "Checks" }],
  },
  {
    title: "Train a model",
    text: "Let several algorithms compete, or use any estimator with the scikit-learn interface. See what the model gets wrong, what it looks at, and what a threshold costs you.",
    icon: BrainCircuitIcon,
    color: "var(--pop-pink)",
    picture: { light: model, dark: modelDark },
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
    picture: { light: changes, dark: changesDark },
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
    picture: { light: triggers, dark: triggersDark },
    alt: "A list of triggers that start at a time, when a file changes, after another trigger, and when an address is called.",
    crop: PAGE,
    links: [{ page: "operate/triggers", label: "Triggers" }],
  },
  {
    title: "Show the result",
    text: "Put key figures, charts and tables on a page for people who never open a flow. They can filter it, watch it on a full screen, or get it by email.",
    icon: ChartColumnIcon,
    color: "var(--pop-orange)",
    picture: { light: report, dark: reportDark },
    alt: "A report about bike trips in a city: two filters, four key figures, the trips of each week in three districts, and who rides.",
    crop: PAGE,
    links: [{ page: "operate/reports", label: "Reports" }],
  },
];
