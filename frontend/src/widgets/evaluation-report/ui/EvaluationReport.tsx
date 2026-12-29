import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ListIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { ActionButton } from "@/shared/kit";

import type { Profit, Report } from "../model/report";
import { classesAt, countsOf, NOTHING } from "../model/threshold";
import { Classes } from "./Classes";
import { type Cell, Confusion } from "./Confusion";
import { Curves } from "./Curves";
import { Fairness } from "./Fairness";
import { ForecastReport } from "./ForecastReport";
import { Groups } from "./Groups";
import { Mistakes } from "./Mistakes";
import { Plot } from "./Plot";
import type { RowValues } from "./RowDetails";
import { RowsSheet, type Wanted } from "./RowsSheet";
import { ThresholdPanel } from "./ThresholdPanel";
import { Warnings } from "./Warnings";

type Props = {
  node: string;
  fingerprint: string;
  report: Report;
  metrics: Record<string, number>;
  /** What can be done with a threshold that somebody chose. */
  thresholdAction?: ((threshold: number) => ReactNode) | undefined;
  onTry?: ((values: RowValues) => void) | undefined;
};

/** One evaluation: how good the model is, where to draw the line, for whom it works and where it fails. */
export function EvaluationReport({ node, fingerprint, report, metrics, thresholdAction, onTry }: Props) {
  const { allowed } = useEnvironment();
  const [threshold, setThreshold] = useState(report.threshold ?? 0.5);
  const [profit, setProfit] = useState<Profit>(report.profit ?? NOTHING);
  const [wanted, setWanted] = useState<Wanted | null>(null);
  const blocked = allowed("dataset:preview");
  const binary = report.thresholds.length > 0;
  const now = report.thresholds.find(([at]) => at === threshold);
  // Another threshold changes them, as it changes the confusion matrix.
  const classes = now ? classesAt(countsOf(now), report.confusion?.labels ?? []) : report.classes;
  const pick = (cell: Cell) => setWanted({ ...cell, ...(binary ? { threshold } : {}) });
  return (
    <div className="space-y-4">
      {report.warnings.length > 0 && <Warnings items={report.warnings} />}
      {binary ? (
        <ThresholdPanel
          report={report}
          threshold={threshold}
          onThreshold={setThreshold}
          profit={profit}
          onProfit={setProfit}
          onPick={pick}
          blocked={blocked}
          action={thresholdAction?.(threshold)}
        />
      ) : (
        report.confusion && (
          <Plot
            title={t`Confusion matrix`}
            hint={t`Rows are the truth, columns the prediction. Click a cell to see its rows`}
          >
            <Confusion {...report.confusion} onPick={pick} blocked={blocked} />
          </Plot>
        )
      )}
      {report.forecast && <ForecastReport forecast={report.forecast} main={report.metric} />}
      <Curves report={report} threshold={binary ? threshold : undefined} />
      {classes.length > 0 && <Classes classes={classes} />}
      {report.groups.map((item) => (
        <Groups key={item.column} item={item} report={report} metrics={metrics} />
      ))}
      {report.fairness.map((item) => (
        <Fairness key={item.column} item={item} />
      ))}
      <Mistakes report={report} />
      <div className="flex justify-end">
        <ActionButton variant="outline" blocked={blocked} onClick={() => setWanted({})}>
          <ListIcon /> <Trans>Show the largest errors</Trans>
        </ActionButton>
      </div>
      <RowsSheet
        node={node}
        fingerprint={fingerprint}
        wanted={wanted}
        onClose={() => setWanted(null)}
        onTry={
          onTry &&
          ((values) => {
            setWanted(null);
            onTry(values);
          })
        }
      />
    </div>
  );
}
