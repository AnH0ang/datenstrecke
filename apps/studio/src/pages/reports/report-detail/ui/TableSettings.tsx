import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon, XIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { columnKind, OPS } from "@/entities/dataset";
import {
  type CellColor,
  COLORS,
  type Listing,
  listingRead,
  listingWrite,
  type ReportItem,
  type Rule,
  RULES,
  type Total,
  TOTALS,
} from "@/entities/report";
import { IconButton } from "@/shared/kit";
import { capital } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import { Input } from "@datenstrecke/ui/components/input";
import { Label } from "@datenstrecke/ui/components/label";
import { MEASURES } from "@/widgets/chart-builder";

import type { Column } from "../model/listing";
import { Choice } from "./Choice";

const NONE = "(none)";
const SCALE = "(scale)";

type Props = {
  item: ReportItem;
  /** The columns of the table, as far as its numbers are known. */
  columns: Column[];
  onChange: (change: Partial<ReportItem>) => void;
};

/** What a table says about its rows: totals, shares and colors, each as a short list. */
export function TableSettings({ item, columns, onChange }: Props) {
  const listing = listingRead(item);
  const set = (change: Partial<Listing>) => onChange(listingWrite({ ...listing, ...change }));
  const { shares, totals, subtotals, colors } = listing;
  const typeOf = (name: string) => columns.find((column) => column.name === name)?.type ?? "";
  const named = (list: Column[]) => list.map(({ name }) => ({ value: name, label: name }));
  const numbers = columns.filter((column) => columnKind(column.type) === "number");
  // Only true and false can be added up besides numbers.
  const added = (name: string) => ["number", "boolean"].includes(columnKind(typeOf(name)));
  const measuresOf = ({ column, measure }: Total) =>
    TOTALS.filter((name) => name === measure || name === "count" || name === "distinct" || added(column));
  const free = (list: Column[], taken: string[]) => list.filter((column) => !taken.includes(column.name));
  const summed = totals.map((total) => total.column);
  // Numbers first, because they are what most tables add up.
  const totalNext = free(numbers, summed)[0] ?? free(columns, summed)[0];
  const shareNext = free(numbers, shares)[0];
  return (
    <div className="space-y-4 pt-1">
      <RowNumber rows={item.rows} onChange={(rows) => onChange({ rows })} />
      <Part
        title={t`Totals of all rows`}
        add={t`Add a total`}
        blocked={!totalNext}
        onAdd={() =>
          totalNext &&
          set({ totals: [...totals, { column: totalNext.name, measure: added(totalNext.name) ? "sum" : "count" }] })
        }
        after={
          totals.length > 0 && (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span className="shrink-0">
                <Trans>And for each</Trans>
              </span>
              <Choice
                label={t`Subtotals for each`}
                value={subtotals || NONE}
                options={[{ value: NONE, label: t`No subtotals` }, ...named(columns)]}
                onChange={(name) => set({ subtotals: name === NONE ? "" : name })}
              />
            </div>
          )
        }
      >
        {totals.map((total, at) => (
          <div key={at} className="flex items-center gap-1.5">
            <Choice
              label={t`Column of total ${at + 1}`}
              value={total.column}
              options={named([
                ...columns.filter((column) => column.name === total.column),
                ...free(
                  columns,
                  totals.map(({ column }) => column),
                ),
              ])}
              onChange={(column) =>
                set({
                  totals: totals.with(at, {
                    column,
                    measure: added(column) || ["count", "distinct"].includes(total.measure) ? total.measure : "count",
                  }),
                })
              }
            />
            <Choice
              label={t`Kind of total ${at + 1}`}
              value={total.measure}
              options={measuresOf(total).map((name) => ({ value: name, label: MEASURES[name] }))}
              onChange={(measure) =>
                set({ totals: totals.with(at, { ...total, measure: measure as Total["measure"] }) })
              }
            />
            <IconButton
              label={t`Remove the total of ${total.column}`}
              onClick={() => set({ totals: totals.toSpliced(at, 1) })}
            >
              <XIcon />
            </IconButton>
          </div>
        ))}
      </Part>
      <Part
        title={t`Shares of the total`}
        add={t`Add a share`}
        blocked={!shareNext}
        onAdd={() => shareNext && set({ shares: [...shares, shareNext.name] })}
      >
        {shares.map((share, at) => (
          <div key={at} className="flex items-center gap-1.5">
            <Choice
              label={t`Column of share ${at + 1}`}
              value={share}
              options={named([...numbers.filter((column) => column.name === share), ...free(numbers, shares)])}
              onChange={(column) => set({ shares: shares.with(at, column) })}
            />
            <IconButton
              label={t`Remove the share of ${share}`}
              onClick={() => set({ shares: shares.toSpliced(at, 1) })}
            >
              <XIcon />
            </IconButton>
          </div>
        ))}
      </Part>
      <Part
        title={t`Colors of cells`}
        add={t`Add a color`}
        blocked={!columns.length}
        onAdd={() => {
          const column = numbers[0] ?? columns[0];
          if (!column) return;
          const rule: Partial<CellColor> = numbers.length ? {} : { op: "eq", value: "" };
          set({ colors: [...colors, { column: column.name, ...rule, color: "blue" }] });
        }}
      >
        {colors.map((color, at) => (
          <ColorRule
            // A new one for each when one is removed, because each keeps what is typed into it.
            key={`${at} ${colors.length}`}
            at={at}
            color={color}
            type={typeOf(color.column)}
            columns={named(columns)}
            share={shares.includes(color.column)}
            onChange={(next) => set({ colors: next ? colors.with(at, next) : colors.toSpliced(at, 1) })}
          />
        ))}
      </Part>
    </div>
  );
}

type PartProps = {
  title: string;
  add: string;
  blocked: boolean;
  onAdd: () => void;
  /** What is about the whole list. */
  after?: ReactNode;
  children: ReactNode;
};

const Part = ({ title, add, blocked, onAdd, after, children }: PartProps) => (
  <fieldset className="min-w-0 space-y-1.5">
    <legend className="mb-1.5 text-xs font-bold">{title}</legend>
    {children}
    <Button variant="outline" size="sm" disabled={blocked} onClick={onAdd}>
      <PlusIcon /> {add}
    </Button>
    {after}
  </fieldset>
);

/** What is typed stays as it is, and counts as soon as it is a number of rows. */
function RowNumber({ rows, onChange }: { rows: number | undefined; onChange: (rows: number) => void }) {
  const [text, setText] = useState(String(rows ?? 20));
  const valid = (value: string) => /^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= 500;
  return (
    <Label className="flex items-center gap-2 text-xs">
      <Trans>Rows, 500 at most</Trans>
      <Input
        value={text}
        inputMode="numeric"
        className="h-8 w-20"
        aria-invalid={!valid(text)}
        onChange={(event) => {
          setText(event.target.value);
          if (valid(event.target.value)) onChange(Number(event.target.value));
        }}
      />
    </Label>
  );
}

type RuleProps = {
  at: number;
  color: CellColor;
  type: string;
  columns: { value: string; label: string }[];
  /** Whether the column shows shares, which is what a rule compares then. */
  share: boolean;
  onChange: (color: CellColor | null) => void;
};

function ColorRule({ at, color, type, columns, share, onChange }: RuleProps) {
  const number = columnKind(type) === "number";
  // As it is typed, because "0." is no number yet that could be written back.
  const [text, setText] = useState(String(color.value ?? ""));
  const compared = (value: string) =>
    number && value.trim() && Number.isFinite(Number(value)) ? Number(value) : value;
  return (
    <div className="space-y-1.5 border-l border-border/20 pl-2">
      <div className="flex items-center gap-1.5">
        <Choice
          label={t`Column of color ${at + 1}`}
          value={color.column}
          options={columns}
          onChange={(column) => onChange({ ...color, column })}
        />
        <Choice
          label={t`Color ${at + 1}`}
          value={color.color}
          options={COLORS.map((name) => ({ value: name, label: capital(name) }))}
          onChange={(name) => onChange({ ...color, color: name as CellColor["color"] })}
        />
        <IconButton label={t`Remove the color of ${color.column}`} onClick={() => onChange(null)}>
          <XIcon />
        </IconButton>
      </div>
      <div className="flex items-center gap-1.5">
        <Choice
          label={t`When color ${at + 1} counts`}
          value={color.op ?? SCALE}
          options={[
            ...(number || !color.op ? [{ value: SCALE, label: t`Low to high` }] : []),
            ...RULES.map((name) => ({ value: name, label: capital(OPS[name]) })),
          ]}
          onChange={(op) => {
            const scale = { column: color.column, color: color.color };
            onChange(op === SCALE ? scale : { ...scale, op: op as Rule, value: compared(text) });
          }}
        />
        {color.op && (
          <Input
            value={text}
            className="h-8 w-24 shrink-0"
            placeholder={share ? "0.05 is 5%" : t`Value`}
            aria-label={t`Value of color ${at + 1}`}
            aria-invalid={number && (!text.trim() || !Number.isFinite(Number(text)))}
            onChange={(event) => {
              setText(event.target.value);
              onChange({ ...color, value: compared(event.target.value) });
            }}
          />
        )}
      </div>
    </div>
  );
}
