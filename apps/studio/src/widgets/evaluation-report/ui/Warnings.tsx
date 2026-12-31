import { t } from "@lingui/core/macro";
import { TriangleAlertIcon } from "lucide-react";

import { Name } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";

import type { Warning } from "../model/report";

const TITLES: Record<string, string> = {
  few_rows: t`Few rows`,
  free_text: t`Texts that are not used`,
  imbalance: t`A rare class`,
  leakage: t`Too good to be true`,
  names: t`Names without a cluster`,
  no_skill: t`No better than a guess`,
  overfitting: t`Learned by heart`,
  seen_rows: t`Measured on rows it knows`,
  shifted: t`Worse than when it was validated`,
  unused_features: t`Features without use`,
};

/** What is worth a second look before anybody relies on the model. */
export const Warnings = ({ items }: { items: Warning[] }) => (
  <div className="space-y-2">
    {items.map((item) => (
      <Alert key={item.code} className="on-bright bg-warning">
        <TriangleAlertIcon />
        <AlertTitle>{TITLES[item.code] ?? item.code}</AlertTitle>
        <AlertDescription>
          <p>
            {item.message.split(/`([^`]+)`/).map((piece, index) =>
              // Every other piece stood in backticks.
              index % 2 ? <Name key={index}>{piece}</Name> : piece,
            )}
            .
          </p>
        </AlertDescription>
      </Alert>
    ))}
  </div>
);
