import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ArrowRightToLineIcon, ListChecksIcon, RotateCcwIcon, TrendingUpIcon } from "lucide-react";

import { Hint, IconButton } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Input } from "@datenstrecke/ui/components/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { type ForecastPoint, short, signed, timeShow } from "@/widgets/evaluation-report";

import { isValid, isYesNo, type Known, planRepeat, type Plans, planSet, plansChanged } from "../model/plans";

type Props = {
  every: string;
  gap: number;
  /** The steps to come. The ones that the model skips have no forecast. */
  points: ForecastPoint[];
  known: Known[];
  plans: Plans;
  onPlans: (plans: Plans) => void;
  onAsk: () => void;
  onReset: () => void;
  /** Whether the forecast on show is one with other plans. */
  changed: boolean;
  pending: boolean;
  planning: boolean;
  /** Not there for a model that looks at nothing that can be planned. */
  onPlan?: () => void;
};

const EMPTY = "empty";
/** The names stay in sight while the steps are scrolled, so they need the background of their row. */
const NAME = "sticky left-0 z-10 bg-inherit font-normal";

type CellProps = { column: Known; time: string; value: string; onChange: (value: string) => void };

/** The value of a column at one step. */
function Cell({ column, time, value, onChange }: CellProps) {
  const label = `${column.name}, ${time}`;
  if (isYesNo(column))
    return (
      <Checkbox
        checked={value === "true"}
        onCheckedChange={(on) => onChange(on === true ? "true" : "false")}
        aria-label={label}
        className="mx-auto block"
      />
    );
  if (column.choices.length)
    return (
      <Select value={value || EMPTY} onValueChange={(next) => onChange(next === EMPTY ? "" : next)}>
        <SelectTrigger size="sm" aria-label={label} className="w-28 font-mono text-xs">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {[...column.choices, EMPTY].map((item) => (
            <SelectItem key={item} value={item} className="font-mono text-xs">
              {item}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  return (
    <Input
      value={value}
      onChange={(event) => onChange(event.target.value)}
      aria-label={label}
      aria-invalid={!isValid(column, value)}
      inputMode="decimal"
      placeholder={EMPTY}
      className="h-8 w-20 px-2 text-right font-mono text-xs md:text-xs"
    />
  );
}

const number = (value: number | null) => (value === null ? "–" : short(value));

/** The forecast as a table with a column for each step, in which the plans for these steps can be changed. */
export function ComingSteps(props: Props) {
  const { every, gap, known, plans, onPlans, changed, pending, planning, onPlan } = props;
  const points = props.points.slice(gap);
  const ranged = points.some((point) => point.range !== null);
  const edited = plansChanged(known, plans).length > 0;
  const valid = known.every((column) => (plans[column.name] ?? []).every((text) => isValid(column, text)));
  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        props.onAsk();
      }}
    >
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className={cn(NAME, "bg-secondary")}>
              <Trans>Step</Trans>
            </TableHead>
            {points.map(({ time }) => (
              <TableHead key={time} className="text-right whitespace-nowrap">
                {timeShow(time, every)}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody className="[&>tr]:bg-card [&>tr:hover]:bg-accent">
          <TableRow>
            <TableHead scope="row" className={cn(NAME, !changed && "font-bold")}>
              <Trans>Forecast</Trans>
            </TableHead>
            {points.map(({ time, predicted }) => (
              <TableCell key={time} className={cn("text-right tabular-nums", !changed && "font-bold")}>
                {number(predicted)}
              </TableCell>
            ))}
          </TableRow>
          {changed && (
            <TableRow>
              <TableHead scope="row" className={cn(NAME, "font-bold")}>
                <Trans>With your plans</Trans>
              </TableHead>
              {points.map(({ time, predicted, planned }) => (
                <TableCell key={time} className="text-right font-bold tabular-nums">
                  {number(planned)}
                  <span className="block text-xs font-normal text-muted-foreground">
                    {predicted === null || planned === null ? "" : signed(planned - predicted, short)}
                  </span>
                </TableCell>
              ))}
            </TableRow>
          )}
          {ranged && (
            <TableRow>
              <TableHead scope="row" className={NAME}>
                <Trans>Range</Trans>
              </TableHead>
              {points.map(({ time, range }) => (
                <TableCell
                  key={time}
                  className="text-right text-xs whitespace-nowrap text-muted-foreground tabular-nums"
                >
                  {range ? `${short(range[0])} – ${short(range[1])}` : "–"}
                </TableCell>
              ))}
            </TableRow>
          )}
          {planning &&
            known.map((column) => (
              <TableRow key={column.name}>
                <TableHead scope="row" className={NAME}>
                  <span className="flex items-center gap-1.5 font-mono text-[0.8125rem]">
                    {column.name}
                    {column.assumed && (
                      <Hint text={t`Nobody has given these values, so the last season is repeated`}>
                        <Badge variant="secondary">
                          <Trans>assumed</Trans>
                        </Badge>
                      </Hint>
                    )}
                    <IconButton
                      type="button"
                      size="icon-xs"
                      label={t`Take the first value of ${column.name} for every step`}
                      onClick={() => onPlans(planRepeat(plans, column.name))}
                    >
                      <ArrowRightToLineIcon />
                    </IconButton>
                  </span>
                </TableHead>
                {points.map(({ time }, index) => (
                  <TableCell key={time} className="text-right">
                    <span className="inline-flex justify-end">
                      <Cell
                        column={column}
                        time={timeShow(time, every)}
                        value={plans[column.name]?.[index] ?? ""}
                        onChange={(value) => onPlans(planSet(plans, column.name, index, value))}
                      />
                    </span>
                  </TableCell>
                ))}
              </TableRow>
            ))}
        </TableBody>
      </Table>
      {planning ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" disabled={pending || !edited || !valid}>
            {pending ? <Spinner /> : <TrendingUpIcon />} <Trans>Forecast with these plans</Trans>
          </Button>
          <Button type="button" variant="outline" disabled={!edited && !changed} onClick={props.onReset}>
            <RotateCcwIcon /> <Trans>Start over</Trans>
          </Button>
          {pending && (
            <span className="text-xs text-muted-foreground">
              <Trans>The model is being loaded.</Trans>
            </span>
          )}
        </div>
      ) : (
        onPlan && (
          <Button type="button" variant="outline" onClick={onPlan}>
            <ListChecksIcon /> <Trans>Try other plans</Trans>
          </Button>
        )
      )}
    </form>
  );
}
