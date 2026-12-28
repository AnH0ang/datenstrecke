import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import {
  ChartColumnIcon,
  ChartLineIcon,
  ChartNoAxesColumnIcon,
  ChartScatterIcon,
  type LucideIcon,
  SquareSplitVerticalIcon,
} from "lucide-react";
import { type ReactNode, useId } from "react";

import { columnKind, type Filter } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { type ChartKind, chartCreate } from "@/shared/api";
import { Combobox, Problem } from "@/shared/kit";
import { Label } from "@/shared/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Skeleton } from "@/shared/ui/skeleton";
import { Spinner } from "@/shared/ui/spinner";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { type ChartSpec, type ColumnType, EVERY, MEASURES, specMissing, specTitle } from "../model/spec";
import { chartNote, ChartPlot } from "./ChartPlot";

const KINDS: Record<ChartKind, { title: string; icon: LucideIcon }> = {
  bar: { title: "Bars", icon: ChartNoAxesColumnIcon },
  line: { title: "Line", icon: ChartLineIcon },
  histogram: { title: "Histogram", icon: ChartColumnIcon },
  scatter: { title: "Scatter", icon: ChartScatterIcon },
  box: { title: "Box plot", icon: SquareSplitVerticalIcon },
};
const NONE = "(one color)";

type Props = {
  /** What is drawn: a dataset, or an older snapshot of it, or a query over the datasets. */
  source: { node: string; snapshot?: string } | { query: string };
  /** What the rows belong to, such as the fingerprint of the snapshot. Another one draws the chart again. */
  version: string;
  columns: ColumnType[];
  filters?: Filter[];
  spec: ChartSpec;
  onSpec: (spec: ChartSpec) => void;
};

/** A chart with everything that can be changed about it. The server counts all rows, and sends only what is drawn. */
export function ChartBuilder({ source, version, columns, filters = [], spec, onSpec }: Props) {
  const { path, query, allowed } = useEnvironment();
  const blocked = allowed("dataset:preview");
  const missing = specMissing(spec);
  const { data, error, isFetching } = useQuery({
    queryKey: ["chart", path.project, query.env, source, version, filters, spec],
    queryFn: async ({ signal }) => ({
      // The numbers and the chart that they are for, so that a new chart is never drawn from the old numbers.
      spec,
      answer: (await chartCreate({ path, query, body: { ...source, ...spec, filters }, signal, throwOnError: true }))
        .data,
    }),
    enabled: !blocked && !missing,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    retry: false,
  });
  const kindOf = (name: string | undefined) => columnKind(columns.find((column) => column.name === name)?.type ?? "");
  const set = (change: Partial<ChartSpec>) => onSpec({ ...spec, ...change });
  const plain = columns.filter((column) => columnKind(column.type) !== "nested");
  const numbers = plain.filter((column) => ["number", "boolean"].includes(columnKind(column.type)));
  const colors = plain.filter((column) => columnKind(column.type) !== "time" && !column.type.startsWith("Float"));
  const { kind } = spec;
  const measured = kind === "bar" || kind === "line";
  const measure = spec.measure ?? "count";
  const axis = kindOf(spec.x);
  return (
    <div className="bg-card">
      <div className="flex flex-wrap items-center gap-3 border-b px-4 py-3">
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          className="flex-wrap"
          aria-label="Type of the chart"
          value={kind}
          onValueChange={(value) => value && set({ kind: value as ChartKind })}
        >
          {Object.entries(KINDS).map(([value, { title, icon: Icon }]) => (
            <ToggleGroupItem key={value} value={value}>
              <Icon /> {title}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        {isFetching && <Spinner className="size-3.5" />}
      </div>
      <div className="grid lg:grid-cols-[minmax(0,1fr)_250px]">
        <div className="order-2 min-w-0 lg:order-1">
          <Problem error={missing ? null : error} blocked={blocked} />
          {missing ? (
            <p className="p-10 text-center text-sm text-muted-foreground">{missing}</p>
          ) : data ? (
            <figure className={cn("space-y-4 p-4", (isFetching || error) && "opacity-60")}>
              <figcaption>
                <div className="font-bold">{specTitle(data.spec, data.answer.every)}</div>
                <div className="text-xs text-muted-foreground">{chartNote(data.answer)}</div>
              </figcaption>
              {data.answer.points.length ? (
                <ChartPlot spec={data.spec} answer={data.answer} />
              ) : (
                <p className="p-10 text-center text-sm text-muted-foreground">No rows to draw</p>
              )}
            </figure>
          ) : (
            !error && !blocked && <Skeleton className="m-4 h-96" aria-busy="true" />
          )}
        </div>
        <div className="order-1 grid content-start gap-4 border-b p-4 sm:grid-cols-2 lg:order-2 lg:grid-cols-1 lg:border-b-0 lg:border-l">
          <Setting title={kind === "scatter" ? "Horizontal axis" : kind === "box" ? "For each" : "Axis"}>
            {(id) => (
              <ColumnChoice
                id={id}
                value={spec.x}
                columns={kind === "scatter" ? plain.filter((item) => columnKind(item.type) !== "text") : plain}
                onChange={(x) => set({ x })}
              />
            )}
          </Setting>
          {measured && (
            <Setting title="Show">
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
            <Setting title={kind === "scatter" ? "Vertical axis" : kind === "box" ? "Spread of" : "Of"}>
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
          {kind !== "box" && (
            <Setting title="Color">
              {(id) => (
                <ColumnChoice
                  id={id}
                  value={spec.color ?? ""}
                  columns={colors}
                  optional
                  onChange={(color) => set({ color })}
                />
              )}
            </Setting>
          )}
          {kind !== "scatter" && axis === "time" && (
            <Setting title="One place for each">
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
          {kind !== "scatter" && axis === "number" && (
            <Setting title="Bins">
              {(id) => (
                <Choice
                  id={id}
                  value={String(spec.bins ?? 20)}
                  options={{ 5: "About 5", 10: "About 10", 20: "About 20", 50: "About 50", 100: "About 100" }}
                  onChange={(value) => set({ bins: Number(value) })}
                />
              )}
            </Setting>
          )}
          {kind !== "scatter" && (axis === "text" || axis === "boolean") && (
            <Setting title="Values shown">
              {(id) => (
                <Choice
                  id={id}
                  value={String(spec.limit ?? 20)}
                  options={{ 5: "First 5", 10: "First 10", 20: "First 20", 50: "First 50", 100: "First 100" }}
                  onChange={(value) => set({ limit: Number(value) })}
                />
              )}
            </Setting>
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
  optional?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <Combobox
      id={id}
      value={optional && !value ? NONE : value}
      mono={!optional || Boolean(value)}
      placeholder="Choose a column"
      options={[
        ...(optional ? [{ value: NONE }] : []),
        ...columns.map((column) => ({ value: column.name, hint: column.type })),
      ]}
      onChange={(next) => onChange(optional && next === NONE ? "" : next)}
    />
  );
}
