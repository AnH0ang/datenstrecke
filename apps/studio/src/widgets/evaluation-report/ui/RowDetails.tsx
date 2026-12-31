import { Trans } from "@lingui/react/macro";
import { FlaskConicalIcon } from "lucide-react";

import { brief } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";

import { type Reason, Reasons } from "./Reasons";

export type RowValues = Record<string, unknown>;

type Props = {
  row: { values: RowValues; reasons: Reason[] };
  /** The columns that are shown, in their order. */
  names: string[];
  /** What the reasons explain. */
  title: string;
  /** Whether reasons move a probability. */
  chance: boolean;
  /** Opens the row in the what-if form. */
  onTry?: ((values: RowValues) => void) | undefined;
};

export const valueShow = (value: unknown) => (value === null ? "–" : textOf(value, JSON.stringify(value)));

/** One row of the data: why the model says what it says, and every value. */
export const RowDetails = ({ row, names, title, chance, onTry }: Props) => (
  <div className="space-y-4 bg-card px-5 pt-1 pb-5">
    {row.reasons.length > 0 && (
      <div className="space-y-2">
        <h4 className="text-xs font-bold">{title}</h4>
        <Reasons reasons={row.reasons} chance={chance} />
      </div>
    )}
    <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs">
      {names.map((name) => (
        <div key={name} className="flex justify-between gap-3">
          <dt className="truncate font-mono text-muted-foreground">{name}</dt>
          <dd className="truncate font-mono" title={valueShow(row.values[name])}>
            {brief(valueShow(row.values[name]))}
          </dd>
        </div>
      ))}
    </dl>
    {onTry && (
      <Button size="sm" variant="outline" onClick={() => onTry(row.values)}>
        <FlaskConicalIcon /> <Trans>What if it were different?</Trans>
      </Button>
    )}
  </div>
);
