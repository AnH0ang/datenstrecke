import {
  BrainCircuitIcon,
  CodeIcon,
  DatabaseIcon,
  FileOutputIcon,
  FunctionSquareIcon,
  GaugeIcon,
  type LucideIcon,
  ShapesIcon,
  SparklesIcon,
  SplitIcon,
  WorkflowIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  source: DatabaseIcon,
  query: WorkflowIcon,
  sql: CodeIcon,
  python: FunctionSquareIcon,
  split: SplitIcon,
  train: BrainCircuitIcon,
  predict: SparklesIcon,
  evaluate: GaugeIcon,
  sink: FileOutputIcon,
};

const LABELS: Record<string, string> = {
  source: "Read files or a table",
  query: "Transform with steps",
  sql: "Transform with SQL",
  python: "Run a Python function",
  split: "Divide rows into parts",
  train: "Fit a model",
  predict: "Score rows with a model",
  evaluate: "Measure a model",
  sink: "Write to a connection",
};

export const nodeTypeLabel = (type: string) => LABELS[type] ?? type;

export function NodeIcon({ type, className = "size-4" }: { type: string; className?: string }) {
  const Icon = ICONS[type] ?? ShapesIcon;
  return <Icon className={className} aria-hidden />;
}
