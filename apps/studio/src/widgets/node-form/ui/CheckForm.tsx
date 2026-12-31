import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronRightIcon, SparklesIcon } from "lucide-react";

import { checkKey, useFlowGraph, type Value } from "@/entities/flow";
import { textOf } from "@/shared/lib/text";
import { Combobox } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";

import { type ColumnInfo, isNumber, isTime, useColumnsOf } from "../model/context";
import { useMetrics } from "../model/schema";
import { BoundsInput } from "./BoundsInput";
import { DriftFields } from "./DriftFields";
import { ExpressionInput } from "./ExpressionInput";
import {
  Choice,
  ColumnSelect,
  ColumnsSelect,
  DataSelect,
  Rows,
  TextInput,
  toMapping,
  valueParse,
  valueShow,
} from "./inputs";
import { amount, cleaned, LimitInput } from "./LimitInput";

const STATISTICS = [
  { value: "min", label: t`smallest value` },
  { value: "max", label: t`largest value` },
  { value: "mean", label: t`mean` },
  { value: "median", label: t`median` },
  { value: "sum", label: t`sum` },
  { value: "std", label: t`standard deviation` },
  { value: "distinct", label: t`distinct values` },
];
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

type Props = {
  check: Value;
  /** Sets what stands under the key of the check. */
  onChange: (value: unknown) => void;
  /** The dataset that is checked. */
  node: string;
  columns: ColumnInfo[];
  kind: string;
  variables: string[];
  disabled?: boolean | undefined;
};

/** The settings of one check. */
export function CheckForm({ check, onChange: set, node, columns, kind, variables, disabled }: Props) {
  const graph = useFlowGraph();
  const metrics = useMetrics();
  const columnsOf = useColumnsOf();
  const key = checkKey(check);
  const value = check[key];
  const inner = (typeof value === "object" && value !== null ? value : {}) as Value;
  const shared = { disabled };
  // A check that only warns needs no second bound for a warning.
  const warns = check.severity === "warn" && !("warn" in inner);
  switch (key) {
    case "not_null":
    case "unique":
      return <ColumnsSelect value={list(value)} onChange={set} columns={columns} {...shared} />;
    case "expr":
      return (
        <ExpressionInput
          value={String(value)}
          onChange={set}
          columns={columns}
          variables={variables}
          placeholder="amount >= 0"
          {...shared}
        />
      );
    case "share": {
      const expression = (name: "where" | "expr", placeholder: string) => (
        <ExpressionInput
          value={textOf(inner[name])}
          onChange={(next) => {
            const { [name]: _, ...rest } = inner;
            // An empty segment is every row, and needs no entry.
            set(next || name === "expr" ? { ...inner, [name]: next } : rest);
          }}
          columns={columns}
          variables={variables}
          placeholder={placeholder}
          {...shared}
        />
      );
      return (
        <div className="space-y-3">
          <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-2 text-sm">
            <span>
              <Trans>Of the rows with</Trans>
            </span>
            {expression("where", t`plan = 'free' (empty is every row)`)}
            <span>
              <Trans>expect that</Trans>
            </span>
            {expression("expr", "prediction = 'urgent'")}
          </div>
          <BoundsInput value={inner} onChange={set} warns={warns} {...shared} />
        </div>
      );
    }
    case "accepted_values":
      return (
        <Rows
          entries={Object.entries(inner)}
          onChange={(entries) => set(toMapping(entries))}
          add={t`Add a column`}
          fresh={() => ["", []]}
          disabled={disabled}
          row={([column, values], update) => (
            <>
              <ColumnSelect value={column} onChange={(next) => update([next, values])} columns={columns} {...shared} />
              <TextInput
                value={list(values).join(", ")}
                onCommit={(next) =>
                  update([
                    column,
                    next
                      .split(",")
                      .map((item) => valueParse(item.trim()))
                      .filter((item) => item !== ""),
                  ])
                }
                placeholder="free, basic, pro"
                {...shared}
              />
            </>
          )}
        />
      );
    case "exists_in": {
      const other = textOf(inner.dataset);
      return (
        <div className="space-y-2">
          <DataSelect
            value={other}
            kind="table"
            except={[node]}
            onChange={(dataset) => set({ ...inner, dataset })}
            {...shared}
          />
          <Rows
            entries={Object.entries((inner.columns ?? {}) as Record<string, string>)}
            onChange={(entries) => set({ ...inner, columns: toMapping(entries) })}
            add={t`Add a column`}
            fresh={() => ["", ""]}
            disabled={disabled}
            row={([column, there], update) => (
              <>
                <ColumnSelect
                  value={column}
                  // The other one often has the same name.
                  onChange={(next) =>
                    update([next, there || (columnsOf(other).some((item) => item.name === next) ? next : "")])
                  }
                  columns={columns}
                  {...shared}
                />
                <span className="self-center text-sm">
                  <Trans>in</Trans>
                </span>
                <ColumnSelect
                  value={there}
                  onChange={(next) => update([column, next])}
                  columns={columnsOf(other)}
                  {...shared}
                />
              </>
            )}
          />
        </div>
      );
    }
    case "statistic": {
      const name = textOf(inner.name);
      return (
        <div className="space-y-3">
          <div className="flex items-center gap-2 text-sm whitespace-nowrap">
            <Choice
              label={t`Statistic`}
              value={name}
              options={[...STATISTICS, { value: "quantile", label: t`quantile` }]}
              onChange={(next) => {
                const { quantile, ...rest } = inner;
                set({ ...rest, name: next, ...(next === "quantile" ? { quantile: quantile ?? 0.95 } : {}) });
              }}
              {...shared}
            />
            {name === "quantile" && (
              <TextInput
                type="number"
                className="w-20"
                value={valueShow(inner.quantile)}
                onCommit={(next) => set({ ...inner, quantile: amount(next) ?? 0.95 })}
                aria-label={t`Quantile, from 0 to 1`}
                {...shared}
              />
            )}
            <Trans>of</Trans>
            <ColumnSelect
              value={textOf(inner.column)}
              onChange={(column) => set({ ...inner, column })}
              columns={name === "distinct" ? columns : columns.filter((column) => isNumber(column.type))}
              {...shared}
            />
          </div>
          <BoundsInput value={inner} onChange={set} warns={warns} {...shared} />
        </div>
      );
    }
    case "row_count":
      return <BoundsInput value={inner} onChange={set} warns={warns} {...shared} />;
    case "usual": {
      const name = textOf(inner.name);
      const number = (field: string, label: string, usual: number) => (
        <>
          <span>{label}</span>
          <TextInput
            type="number"
            value={valueShow(inner[field])}
            onCommit={(next) => set(cleaned({ ...inner, [field]: amount(next) }))}
            placeholder={String(usual)}
            aria-label={label}
            {...shared}
          />
        </>
      );
      return (
        <div className="space-y-3 text-sm">
          <div className="flex items-center gap-2 whitespace-nowrap">
            <Choice
              label={t`Statistic`}
              value={name}
              options={[{ value: "rows", label: t`number of rows` }, ...STATISTICS]}
              onChange={(next) => {
                const { column, ...rest } = inner;
                set({ ...rest, name: next, ...(next === "rows" ? {} : { column: column ?? "" }) });
              }}
              {...shared}
            />
            {name !== "rows" && (
              <>
                <Trans>of</Trans>
                <ColumnSelect
                  value={textOf(inner.column)}
                  onChange={(column) => set({ ...inner, column })}
                  columns={name === "distinct" ? columns : columns.filter((column) => isNumber(column.type))}
                  {...shared}
                />
              </>
            )}
          </div>
          <LimitInput
            value={inner}
            field="spread"
            word={t`beyond`}
            unit={t`usual distances`}
            placeholder="6"
            warns={warns}
            onChange={set}
            {...shared}
          />
          <p className="text-xs text-muted-foreground">
            <Trans>
              From the median of the last builds. The usual distance is the median of how far they lie from it. Passes
              until there are 8 builds.
            </Trans>
          </p>
          <Collapsible>
            <CollapsibleTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="-ml-2 text-muted-foreground [&[data-state=open]>svg]:rotate-90"
              >
                <ChevronRightIcon className="transition-transform" /> <Trans>What it learns from</Trans>
              </Button>
            </CollapsibleTrigger>
            <CollapsibleContent className="grid grid-cols-[minmax(0,1fr)_6rem] items-center gap-x-2 gap-y-1.5 pt-1">
              {number("builds", t`The last builds, at most`, 30)}
              {number("min_change", t`Always allowed, as a share of the median`, 0.01)}
            </CollapsibleContent>
          </Collapsible>
        </div>
      );
    }
    case "freshness":
      return (
        <div className="space-y-3">
          <ColumnSelect
            value={textOf(inner.column)}
            onChange={(column) => set({ ...inner, column })}
            columns={columns.filter((column) => isTime(column.type))}
            {...shared}
          />
          <LimitInput
            value={inner}
            field="max_age"
            word={t`after`}
            unit={t`such as 2d`}
            text
            warns={warns}
            onChange={set}
            {...shared}
          />
        </div>
      );
    case "schema":
      return (
        <div className="space-y-2">
          <Rows
            entries={Object.entries(inner)}
            onChange={(entries) => set(toMapping(entries))}
            add={t`Add a column`}
            fresh={() => ["", "String"]}
            disabled={disabled}
            row={([column, name], update) => (
              <>
                <ColumnSelect
                  value={column}
                  onChange={(next) => update([next, columns.find((item) => item.name === next)?.type ?? name])}
                  columns={columns}
                  {...shared}
                />
                <TextInput value={String(name)} onCommit={(next) => update([column, next])} {...shared} />
              </>
            )}
          />
          {!disabled && columns.length > 0 && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => set(Object.fromEntries(columns.map((column) => [column.name, column.type])))}
            >
              <SparklesIcon /> <Trans>Pin the current schema</Trans>
            </Button>
          )}
        </div>
      );
    case "metric":
      return (
        <div className="space-y-3">
          <Combobox
            free
            value={textOf(inner.name)}
            // An evaluation can have more, such as parity_gender from its fairness report.
            options={[...metrics, ...(kind === "evaluation" ? ["profit"] : [])].map((name) => ({ value: name }))}
            onChange={(name) => set({ ...inner, name })}
            {...shared}
          />
          <BoundsInput
            value={inner}
            onChange={set}
            warns={warns}
            sides={{ min: t`at least`, max: t`at most`, min_delta: t`least change` }}
            {...shared}
          />
        </div>
      );
    case "drift":
      return (
        <div className="space-y-3">
          <Choice
            label={t`Reference`}
            value={textOf(inner.against, "previous")}
            options={[
              { value: "previous", label: t`previous snapshot` },
              ...graph.nodes
                .filter((node) => node.kind === "model")
                .map((node) => ({ value: node.name, label: t`training data of ${node.name}` })),
            ]}
            onChange={(against) => set({ ...inner, against })}
            {...shared}
          />
          <DriftFields value={inner} onChange={set} columns={columns} warns={warns} {...shared} />
        </div>
      );
    case "approval":
      return <TextInput value={String(value)} onCommit={set} placeholder="prod" {...shared} />;
    default:
      return (
        <p className="text-sm text-muted-foreground">
          <Trans>Edit this check as YAML.</Trans>
        </p>
      );
  }
}
