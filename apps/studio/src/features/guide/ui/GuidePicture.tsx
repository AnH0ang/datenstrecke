import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { CheckIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { Picture } from "../model/chapters";

const Line = ({ className, children }: { className?: string; children: ReactNode }) => (
  <div className={cn("flex items-center gap-2 border-b border-border/20 px-2 py-1 last:border-0", className)}>
    {children}
  </div>
);

const Rows = ({ head, rows }: { head: string[]; rows: string[][] }) => (
  <>
    {[head, ...rows].map((cells, index) => (
      <Line key={cells.join()} className={cn(index === 0 && "bg-secondary font-bold")}>
        {cells.map((cell, column) => (
          <span key={head[column]} className={cn("flex-1 truncate", column > 1 && "text-right")}>
            {cell}
          </span>
        ))}
      </Line>
    ))}
  </>
);

const Bar = ({ name, share }: { name: string; share: number }) => (
  <div className="flex items-center gap-2">
    <span className="w-24 truncate text-right">{name}</span>
    <span className="h-2.5 rounded-sm border bg-chart-2" style={{ width: `${share * 50}%` }} />
  </div>
);

const Figure = ({ name, value }: { name: string; value: string }) => (
  <div className="flex-1 rounded-md border bg-card px-2 py-1.5">
    <div className="truncate text-muted-foreground">{name}</div>
    <div className="text-lg leading-tight font-bold">{value}</div>
  </div>
);

const HISTOGRAM = [9, 7, 5, 4, 3, 2.5, 2, 2, 2.5, 3, 4, 3];

/** What the churn example shows in these places. The names are those of its columns, in every language. */
const PICTURES: Record<Picture, ReactNode> = {
  rows: (
    <Rows
      head={["customer_id", "plan", "spend", "churned"]}
      rows={[
        ["1041", "pro", "318.20", "false"],
        ["1042", "free", "12.40", "true"],
        ["1043", "basic", "69.15", "false"],
        ["1044", "pro", "126.40", "false"],
      ]}
    />
  ),
  checks: ["unique customer_id", "not_null churned", "tenure_days >= 0", "row_count >= 1000"].map((check) => (
    <Line key={check} className="py-1.5">
      <CheckIcon className="on-bright size-3.5 rounded-full border bg-success p-0.5" />
      {check}
    </Line>
  )),
  query: (
    <>
      <div className="border-b bg-secondary px-2 py-1.5 leading-relaxed">
        <b>SELECT</b> plan, <b>AVG</b>(spend) <b>AS</b> spend
        <br />
        <b>FROM</b> features <b>GROUP BY</b> plan
      </div>
      <Rows
        head={["plan", "spend"]}
        rows={[
          ["pro", "214.85"],
          ["basic", "96.20"],
        ]}
      />
    </>
  ),
  figures: (
    <div className="flex h-full items-center gap-2 p-2">
      <Figure name="roc_auc" value="0.84" />
      <Figure name="accuracy" value="0.76" />
      <Figure name="f1" value="0.69" />
    </div>
  ),
  reasons: (
    <div className="flex h-full flex-col justify-center gap-1.5 p-2">
      <Bar name="days_since_seen" share={1} />
      <Bar name="n_purchases" share={0.7} />
      <Bar name="tenure_days" share={0.5} />
      <Bar name="spend" share={0.35} />
      <Bar name="plan" share={0.15} />
    </div>
  ),
  report: (
    <div className="flex h-full gap-2 p-2">
      <div className="flex w-20 flex-col justify-center gap-2">
        <Figure name="customers" value="5,000" />
        <Figure name="churned" value="41 %" />
      </div>
      <div className="flex flex-1 items-end gap-0.5 border-b px-1">
        {HISTOGRAM.map((height, index) => (
          // The bars never change.
          <span key={index} className="flex-1 border bg-chart-1" style={{ height: `${height * 10}%` }} />
        ))}
      </div>
    </div>
  ),
};

/** Stands in for a page that has no data yet. The card says so in words, because a low window has no room for it. */
export const GuidePicture = ({ picture }: { picture: Picture }) => (
  <div
    aria-hidden
    data-slot="guide-picture"
    className="relative h-34 shrink-0 overflow-hidden rounded-md border bg-background font-mono text-[0.6875rem] [@media(max-height:34rem)]:hidden"
  >
    {PICTURES[picture]}
    <span className="absolute right-1.5 bottom-1.5 rounded-sm border bg-card px-1.5 py-0.5 font-sans font-bold">
      <Trans>Example</Trans>
    </span>
  </div>
);
