import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";

import { count, percent } from "@/shared/lib/format";
import { Hint } from "@/shared/kit";

export type Cell = { actual: string; predicted: string };

type Props = {
  labels: string[];
  counts: number[][];
  /** Opens the rows of a cell. */
  onPick?: ((cell: Cell) => void) | undefined;
  /** Why the rows of a cell cannot be seen. */
  blocked?: string | undefined;
};

/** Rows are the truth, columns the prediction. A click on a cell shows what is in it. */
export function Confusion({ labels, counts, onPick, blocked }: Props) {
  const most = Math.max(...counts.flat(), 1);
  return (
    <div className="overflow-auto">
      <table className="w-full border-separate border-spacing-1 text-center text-sm">
        <thead>
          <tr>
            {/* As narrow as its labels, so that the counts fill the card like the plots beside them. */}
            <th className="w-px pr-2 text-right text-xs font-normal whitespace-nowrap text-muted-foreground">
              <Trans>is ↓ said →</Trans>
            </th>
            {labels.map((label) => (
              <th key={label} className="pb-1 font-mono text-xs font-normal text-muted-foreground">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {counts.map((row, truth) => {
            const actual = labels[truth] ?? "";
            const whole = row.reduce((sum, value) => sum + value, 0);
            return (
              <tr key={actual}>
                <th className="pr-2 text-right font-mono text-xs font-normal whitespace-nowrap text-muted-foreground">
                  {actual}
                </th>
                {row.map((value, place) => {
                  const predicted = labels[place] ?? "";
                  const text = t`${count(value)} rows are ${actual} and predicted ${predicted}: ${percent(whole ? value / whole : 0)} of all ${actual}`;
                  const open = onPick && !blocked && value > 0;
                  return (
                    <td key={predicted} className="p-0">
                      <Hint
                        text={open ? t`${text}. Click to see them` : blocked && onPick ? `${text}. ${blocked}` : text}
                      >
                        <button
                          type="button"
                          aria-label={text}
                          aria-disabled={!open}
                          onClick={() => open && onPick({ actual, predicted })}
                          className={cn(
                            "flex h-16 w-full min-w-14 flex-col items-center justify-center rounded-md border tabular-nums",
                            open ? "hover:shadow-xs" : "cursor-default!",
                          )}
                          style={{
                            background: `color-mix(in oklab, var(${truth === place ? "--chart-2" : "--chart-1"}) ${Math.round((value / most) * 45) + 4}%, var(--card))`,
                          }}
                        >
                          <span className="text-base font-bold">{count(value)}</span>
                          <span className="text-xs text-muted-foreground">{percent(whole ? value / whole : 0)}</span>
                        </button>
                      </Hint>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
