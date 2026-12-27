import type { Action, Row, Step } from "../plans";

// The churn example on a sheet of 400 by 560.
const SOURCES = [
  { name: "events", x: 92, y: 28 },
  { name: "customers", x: 308, y: 28 },
];
const STEPS: { name: Step; x: number; y: number }[] = [
  { name: "summarize_activity", x: 92, y: 106 },
  { name: "join_features", x: 200, y: 190 },
  { name: "rate_by_plan", x: 92, y: 274 },
  { name: "bin_recency", x: 308, y: 274 },
  { name: "split_customers", x: 92, y: 358 },
  { name: "train_churn", x: 200, y: 442 },
  { name: "evaluate_churn", x: 92, y: 526 },
  { name: "score_customers", x: 308, y: 526 },
];
const WIRES = [
  "M92 46V84",
  "M92 128C92 156 164 140 164 168",
  "M308 46V120C308 160 236 134 236 168",
  "M164 212C164 240 92 224 92 252",
  "M236 212C236 240 308 224 308 252",
  "M272 296C272 324 128 308 128 336",
  "M344 296V504",
  "M128 380C128 408 200 392 200 420",
  "M56 380V504",
];
/** What carries the model is dashed, as in the Studio. */
const MODEL_WIRES = ["M164 464C164 492 128 476 128 504", "M236 464C236 492 272 476 272 504"];

export const FILLS: Record<Action, string> = {
  build: "bg-main",
  reuse: "bg-secondary-background",
  keep: "bg-pop-pink",
};

const at = ({ x, y }: { x: number; y: number }) => ({ left: `${x / 4}%`, top: `${y / 5.6}%` });
const CARD = "absolute grid -translate-1/2 place-items-center border font-semibold";

type Props = { plan: Row[]; edited: Step; onEdit: (step: Step) => void };

/** The steps of the churn example, coloured by what the plan does with them. */
export function Flow({ plan, edited, onEdit }: Props) {
  return (
    <div
      role="group"
      aria-label="Steps of the churn example"
      className="@container relative mx-auto aspect-400/560 w-full max-w-120 lg:max-w-none"
    >
      <svg viewBox="0 0 400 560" aria-hidden className="absolute inset-0 size-full fill-none stroke-(--wire)">
        <marker
          id="port"
          viewBox="0 0 12 12"
          refX="6"
          refY="6"
          markerWidth="12"
          markerHeight="12"
          markerUnits="userSpaceOnUse"
        >
          <circle cx="6" cy="6" r="4" strokeWidth="1.75" className="fill-secondary-background" />
        </marker>
        {[...WIRES, ...MODEL_WIRES].map((d) => (
          <path
            key={d}
            d={d}
            strokeWidth="2"
            strokeDasharray={MODEL_WIRES.includes(d) ? "5 5" : undefined}
            markerStart="url(#port)"
            markerEnd="url(#port)"
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>
      <div className="font-mono text-[clamp(0.6875rem,3.3cqi,0.9375rem)]/[1.2]">
        {SOURCES.map((source) => (
          <span
            key={source.name}
            style={at(source)}
            className={`${CARD} h-[6.4%] w-[27%] rounded-md bg-pop-lime text-main-foreground`}
          >
            {source.name}
          </span>
        ))}
        {STEPS.map((step) => (
          <button
            key={step.name}
            type="button"
            style={at(step)}
            aria-pressed={step.name === edited}
            onClick={() => onEdit(step.name)}
            className={`${CARD} h-[7.9%] w-[43%] rounded-[14px] transition-colors outline-offset-3 hover:shadow-sm aria-pressed:outline-3 aria-pressed:outline-foreground ${FILLS[plan.find((row) => row.step === step.name)?.action ?? "reuse"]}`}
          >
            {step.name}
          </button>
        ))}
      </div>
    </div>
  );
}
