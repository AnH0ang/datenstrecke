import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronRightIcon } from "lucide-react";

import type { Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";

import type { ColumnInfo } from "../model/context";
import { driftBounds, measureSet } from "../model/drift";
import { Choice, ColumnSelect, ColumnsSelect, type Common, Rows } from "./inputs";
import { cleaned, LimitInput } from "./LimitInput";

const MEASURES = [
  { value: "psi", label: "PSI", unit: "PSI" },
  { value: "jensen_shannon", label: t`Jensen-Shannon distance`, unit: t`from 0 to 1` },
  { value: "kolmogorov_smirnov", label: t`Kolmogorov-Smirnov distance`, unit: t`from 0 to 1` },
  { value: "total_variation", label: t`Total variation`, unit: t`of the rows` },
];

type Props = Common & {
  /** What stands under `drift`. */
  value: Value;
  onChange: (value: Value) => void;
  columns: ColumnInfo[];
  /** The check only warns, so one limit is enough. */
  warns: boolean;
};

/** How drift is measured, how much of it is too much, and what counts for single columns. */
export function DriftFields({ value, onChange, columns, warns, disabled }: Props) {
  const measure = textOf(value.measure, "psi");
  const own = driftBounds(value.bounds);
  const chosen = Array.isArray(value.columns) ? value.columns.map(String) : [];
  const shared = { disabled };
  return (
    <>
      <Choice
        label={t`Measure`}
        value={measure}
        options={MEASURES.map(({ value: name, label }) => ({ value: name, label }))}
        onChange={(next) => onChange(measureSet(value, next))}
        {...shared}
      />
      <LimitInput
        value={value}
        // The older name stands in many files, so it stays the one for this measure.
        field={measure === "psi" && value.max === undefined ? "max_psi" : "max"}
        word={t`above`}
        unit={MEASURES.find((item) => item.value === measure)?.unit ?? ""}
        placeholder={measure === "psi" ? "0.2" : "0.1"}
        warns={warns}
        onChange={onChange}
        {...shared}
      />
      <div className="space-y-1.5">
        <ColumnsSelect
          value={chosen}
          onChange={(next) =>
            onChange({ ...cleaned({ ...value, columns: undefined }), ...(next.length ? { columns: next } : {}) })
          }
          columns={columns}
          {...shared}
        />
        <p className="text-xs text-muted-foreground">
          <Trans>The columns to compare. Without any, all that both sides have, except times and free text.</Trans>
        </p>
      </div>
      <Collapsible defaultOpen={own.length > 0}>
        <CollapsibleTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="-ml-2 text-muted-foreground [&[data-state=open]>svg]:rotate-90"
          >
            <ChevronRightIcon className="transition-transform" /> <Trans>Bounds for single columns</Trans>
          </Button>
        </CollapsibleTrigger>
        <CollapsibleContent className="pt-1">
          <Rows
            entries={own}
            onChange={(entries) => {
              const { bounds: _, ...rest } = value;
              onChange(entries.length ? { ...rest, bounds: Object.fromEntries(entries) } : rest);
            }}
            add={t`Add a column`}
            fresh={(): [string, Value] => ["", {}]}
            row={([column, limits], update) => (
              <div className="min-w-0 flex-1 space-y-2">
                <ColumnSelect
                  value={column}
                  onChange={(next) => update([next, limits])}
                  columns={chosen.length ? columns.filter(({ name }) => chosen.includes(name)) : columns}
                  {...shared}
                />
                <Choice
                  label={t`Measure of the column`}
                  value={textOf(limits.measure, "same")}
                  options={[
                    { value: "same", label: t`With the same measure` },
                    ...MEASURES.map(({ value: name, label }) => ({ value: name, label })),
                  ]}
                  // Its bounds were on another scale.
                  onChange={(next) => update([column, next === "same" ? {} : { measure: next }])}
                  {...shared}
                />
                <LimitInput
                  value={limits}
                  field="max"
                  word={t`above`}
                  placeholder={limits.measure === undefined ? t`as above` : limits.measure === "psi" ? "0.2" : "0.1"}
                  warns={warns && !("warn" in limits)}
                  onChange={(next) => update([column, next])}
                  {...shared}
                />
              </div>
            )}
            {...shared}
          />
        </CollapsibleContent>
      </Collapsible>
    </>
  );
}
