import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import {
  ChartAreaIcon,
  ChartColumnIcon,
  ChartLineIcon,
  ChartNoAxesColumnIcon,
  ChartScatterIcon,
  Grid3x3Icon,
  HashIcon,
  type LucideIcon,
  SquareSplitVerticalIcon,
} from "lucide-react";
import { type ReactNode, useId, useRef } from "react";

import { columnKind, type Filter } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { type ChartKind, chartCreate } from "@/shared/api";
import { Combobox, Problem } from "@/shared/kit";
import { Label } from "@datenstrecke/ui/components/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { Switch } from "@datenstrecke/ui/components/switch";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import {
  allows,
  type ChartSpec,
  type ColumnType,
  EVERY,
  isMeasured,
  MEASURES,
  specFit,
  specMissing,
  specTitle,
} from "../model/spec";
import { chartNote, ChartPlot } from "./ChartPlot";
import { PictureMenu } from "./PictureMenu";
import { ReferenceList } from "./ReferenceList";

const KINDS: Record<ChartKind, { title: string; icon: LucideIcon }> = {
  bar: { title: t`Bars`, icon: ChartNoAxesColumnIcon },
  line: { title: t`Line`, icon: ChartLineIcon },
  area: { title: t`Area`, icon: ChartAreaIcon },
  histogram: { title: t`Histogram`, icon: ChartColumnIcon },
  scatter: { title: t`Scatter`, icon: ChartScatterIcon },
  box: { title: t`Box plot`, icon: SquareSplitVerticalIcon },
  heatmap: { title: t`Heat map`, icon: Grid3x3Icon },
  figure: { title: t`Key figure`, icon: HashIcon },
};

type Props = {
  /** What is drawn: a dataset, or an older snapshot of it, or a query over the datasets. */
  source: { node: string; snapshot?: string } | { query: string };
  /** What the rows belong to, such as the fingerprint of the snapshot. Another one draws the chart again. */
  version: string;
  columns: ColumnType[];
  filters?: Filter[];
  spec: ChartSpec;
  onSpec: (spec: ChartSpec) => void;
  /** What else can be done with the chart. */
  actions?: ReactNode;
};

/** A chart with everything that can be changed about it. The server counts all rows, and sends only what is drawn. */
export function ChartBuilder({ source, version, columns, filters = [], spec, onSpec, actions }: Props) {
  const { path, query, allowed } = useEnvironment();
  const plot = useRef<HTMLDivElement>(null);
  const blocked = allowed("dataset:preview");
  const missing = specMissing(spec);
  // How the numbers are drawn changes none of them.
  const { share, log, references, ...asked } = spec;
  const { data, error, isFetching } = useQuery({
    queryKey: ["chart", path.project, query.env, source, version, filters, asked],
    queryFn: async ({ signal }) => ({
      // The numbers and the chart that they are for, so that a new chart is never drawn from the old numbers.
      spec: asked,
      answer: (await chartCreate({ path, query, body: { ...source, ...asked, filters }, signal, throwOnError: true }))
        .data,
    }),
    enabled: !blocked && !missing,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    retry: false,
  });
  const drawn =
    data && specFit({ ...data.spec, share: share ?? false, log: log ?? false, references: references ?? [] });
  const kindOf = (name: string | undefined) => columnKind(columns.find((column) => column.name === name)?.type ?? "");
  const set = (change: Partial<ChartSpec>) => onSpec(specFit({ ...spec, ...change }));
  const plain = columns.filter((column) => columnKind(column.type) !== "nested");
  const numbers = plain.filter((column) => ["number", "boolean"].includes(columnKind(column.type)));
  const colors = plain.filter((column) => columnKind(column.type) !== "time" && !column.type.startsWith("Float"));
  const { kind } = spec;
  const measured = isMeasured(kind);
  const measure = spec.measure ?? "count";
  // The settings of an axis count for both axes of a heat map.
  const times = plain.filter((column) => columnKind(column.type) === "time");
  const axes =
    kind === "figure"
      ? spec.trend
        ? ["time"]
        : []
      : [kindOf(spec.x), ...(kind === "heatmap" && spec.row ? [kindOf(spec.row)] : [])];
  return (
    <div className="flex min-h-full flex-col bg-card">
      <div className="flex flex-wrap items-center gap-3 border-b px-4 py-3">
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          className="max-w-full overflow-x-auto"
          aria-label={t`Type of the chart`}
          value={kind}
          onValueChange={(value) => value && set({ kind: value as ChartKind })}
        >
          {Object.entries(KINDS).map(([value, { title, icon: Icon }]) => (
            <ToggleGroupItem key={value} value={value} className="shrink-0">
              <Icon /> {title}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        {isFetching && <Spinner className="size-3.5" />}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {kind !== "figure" && (
            <PictureMenu
              holder={plot}
              title={drawn ? specTitle(drawn, data.answer.every) : ""}
              answer={data?.answer.points.length ? data.answer : undefined}
            />
          )}
          {actions}
        </div>
      </div>
      <div className="grid flex-1 lg:grid-cols-[minmax(0,1fr)_250px]">
        <div className="order-2 min-w-0 lg:order-1">
          <Problem error={missing ? null : error} blocked={blocked} />
          {missing ? (
            <p className="p-10 text-center text-sm text-muted-foreground">{missing}</p>
          ) : data && drawn ? (
            <figure className={cn("space-y-4 p-4", (isFetching || error) && "opacity-60")}>
              <figcaption>
                <div className="font-bold">{specTitle(drawn, data.answer.every)}</div>
                <div className="text-xs text-muted-foreground">{chartNote(data.answer)}</div>
              </figcaption>
              {data.answer.points.length ? (
                <div ref={plot}>
                  <ChartPlot spec={drawn} answer={data.answer} />
                </div>
              ) : (
                <p className="p-10 text-center text-sm text-muted-foreground">
                  <Trans>No rows to draw</Trans>
                </p>
              )}
            </figure>
          ) : (
            !error && !blocked && <Skeleton className="m-4 h-96" aria-busy="true" />
          )}
        </div>
        <div className="order-1 grid content-start gap-4 border-b p-4 sm:grid-cols-2 lg:order-2 lg:grid-cols-1 lg:border-b-0 lg:border-l">
          {kind !== "figure" && (
            <Setting
              title={
                kind === "scatter" || kind === "heatmap" ? t`Horizontal axis` : kind === "box" ? t`For each` : t`Axis`
              }
            >
              {(id) => (
                <ColumnChoice
                  id={id}
                  value={spec.x}
                  columns={kind === "scatter" ? plain.filter((item) => columnKind(item.type) !== "text") : plain}
                  onChange={(x) => set({ x })}
                />
              )}
            </Setting>
          )}
          {kind === "heatmap" && (
            <Setting title={t`Vertical axis`}>
              {(id) => <ColumnChoice id={id} value={spec.row ?? ""} columns={plain} onChange={(row) => set({ row })} />}
            </Setting>
          )}
          {measured && (
            <Setting title={t`Show`}>
              {(id) => (
                <Choice
                  id={id}
                  value={measure}
                  options={MEASURES}
                  onChange={(value) => set({ measure: value as NonNullable<ChartSpec["measure"]> })}
                />
              )}
            </Setting>
          )}
          {(kind === "scatter" || kind === "box" || (measured && measure !== "count")) && (
            <Setting title={kind === "scatter" ? t`Vertical axis` : kind === "box" ? t`Spread of` : t`Of`}>
              {(id) => (
                <ColumnChoice
                  id={id}
                  value={spec.y ?? ""}
                  columns={measured && measure === "distinct" ? plain : numbers}
                  onChange={(y) => set({ y })}
                />
              )}
            </Setting>
          )}
          {kind === "figure" && (times.length > 0 || spec.trend) && (
            <Setting title={t`Compare over time`}>
              {(id) => (
                <ColumnChoice
                  id={id}
                  value={spec.trend ?? ""}
                  columns={times}
                  optional={t`(no comparison)`}
                  onChange={(trend) => set({ trend })}
                />
              )}
            </Setting>
          )}
          {!["box", "heatmap", "figure"].includes(kind) && (
            <Setting title={t`Color`}>
              {(id) => (
                <ColumnChoice
                  id={id}
                  value={spec.color ?? ""}
                  columns={colors}
                  optional={t`(one color)`}
                  onChange={(color) => set({ color })}
                />
              )}
            </Setting>
          )}
          {kind !== "scatter" && axes.includes("time") && (
            <Setting title={kind === "figure" ? t`The last` : t`One place for each`}>
              {(id) => (
                <Choice
                  id={id}
                  value={spec.every ?? "auto"}
                  options={EVERY}
                  onChange={(value) => set({ every: value as NonNullable<ChartSpec["every"]> })}
                />
              )}
            </Setting>
          )}
          {kind !== "scatter" && axes.includes("number") && (
            <Setting title={t`Bins`}>
              {(id) => (
                <Choice
                  id={id}
                  value={String(spec.bins ?? 20)}
                  options={{ 5: t`About 5`, 10: t`About 10`, 20: t`About 20`, 50: t`About 50`, 100: t`About 100` }}
                  onChange={(value) => set({ bins: Number(value) })}
                />
              )}
            </Setting>
          )}
          {kind !== "scatter" && (axes.includes("text") || axes.includes("boolean")) && (
            <Setting title={t`Values shown`}>
              {(id) => (
                <Choice
                  id={id}
                  value={String(spec.limit ?? 20)}
                  options={{ 5: t`First 5`, 10: t`First 10`, 20: t`First 20`, 50: t`First 50`, 100: t`First 100` }}
                  onChange={(value) => set({ limit: Number(value) })}
                />
              )}
            </Setting>
          )}
          {allows.share(spec) && (
            <Toggled title={t`Share of the whole`} value={spec.share ?? false} onChange={(share) => set({ share })} />
          )}
          {allows.log(spec) && (
            <Toggled title={t`Logarithmic axis`} value={spec.log ?? false} onChange={(log) => set({ log })} />
          )}
          {allows.references(spec) && (
            <ReferenceList
              // What is half typed belongs to one kind of chart.
              key={kind === "figure" ? "goal" : "lines"}
              goal={kind === "figure"}
              references={spec.references ?? []}
              onChange={(references) => set({ references })}
            />
          )}
        </div>
      </div>
    </div>
  );
}

function Setting({ title, children }: { title: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="min-w-0 space-y-1.5">
      <Label htmlFor={id}>{title}</Label>
      {children(id)}
    </div>
  );
}

function Toggled({ title, value, onChange }: { title: string; value: boolean; onChange: (value: boolean) => void }) {
  const id = useId();
  return (
    <div className="flex items-center justify-between gap-2 sm:self-end lg:self-auto">
      <Label htmlFor={id}>{title}</Label>
      <Switch id={id} checked={value} onCheckedChange={onChange} />
    </div>
  );
}

function Choice({
  id,
  value,
  options,
  onChange,
}: {
  id: string;
  value: string;
  options: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {Object.entries(options).map(([key, title]) => (
          <SelectItem key={key} value={key}>
            {title}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function ColumnChoice({
  id,
  value,
  columns,
  optional,
  onChange,
}: {
  id: string;
  value: string;
  columns: ColumnType[];
  /** What stands there without a column, for a setting that needs none. */
  optional?: string;
  onChange: (value: string) => void;
}) {
  return (
    <Combobox
      id={id}
      value={optional && !value ? optional : value}
      mono={!optional || Boolean(value)}
      placeholder={t`Choose a column`}
      options={[
        ...(optional ? [{ value: optional }] : []),
        ...columns.map((column) => ({ value: column.name, hint: column.type })),
      ]}
      onChange={(next) => onChange(optional && next === optional ? "" : next)}
    />
  );
}
