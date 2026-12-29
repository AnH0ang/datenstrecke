import {
  ChartColumnIcon,
  ChevronDownIcon,
  HashIcon,
  type LucideIcon,
  PlusIcon,
  Table2Icon,
  Trash2Icon,
  TypeIcon,
} from "lucide-react";
import { useRef } from "react";

import { type Report, type ReportItem, type Width, widthOf, WIDTHS } from "@/entities/report";
import { IconButton, Sortable, SortableGrip, SortableRow } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/shared/ui/collapsible";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Switch } from "@/shared/ui/switch";
import { Textarea } from "@/shared/ui/textarea";
import { specRead, specTitle } from "@/widgets/chart-builder";

import type { Column } from "../model/listing";
import { SendSettings } from "./SendSettings";
import { TableSettings } from "./TableSettings";

const ICONS: Record<ReportItem["type"], LucideIcon> = { chart: ChartColumnIcon, table: Table2Icon, text: TypeIcon };

/** What an item is called as long as it has no title. */
const placeholder = (item: ReportItem) => {
  const spec = item.type === "chart" ? specRead(item) : undefined;
  return spec ? specTitle(spec) : item.type === "table" ? "Table" : "No title";
};

type Props = {
  report: Report;
  /** The columns of a table, once its numbers are there. */
  columnsOf: (item: ReportItem) => Column[] | undefined;
  onChange: (change: Partial<Report>) => void;
};

/** The parts of a report as a list: their order, their size and their titles. The page beside it follows. */
export function ReportEditor({ report, columnsOf, onChange }: Props) {
  const { items } = report;
  // An item has no name, so each one gets a number that it keeps while it moves.
  const numbers = useRef(new WeakMap<ReportItem, number>());
  const next = useRef(1);
  const idOf = (item: ReportItem) => {
    const known = numbers.current.get(item) ?? next.current++;
    numbers.current.set(item, known);
    return known;
  };
  const ids = items.map(idOf);
  const set = (index: number, change: Partial<ReportItem>) => {
    const changed = { ...(items[index] as ReportItem), ...change };
    numbers.current.set(changed, ids[index] as number);
    onChange({ items: items.with(index, changed) });
  };
  const move = (from: number, to: number) => {
    const moved = items.toSpliced(from, 1);
    onChange({ items: moved.toSpliced(to, 0, items[from] as ReportItem) });
  };
  return (
    // Above the report where there is no room beside it.
    <Card className="order-first gap-4 py-5 lg:order-0 print:hidden">
      <CardHeader className="px-5">
        <CardTitle>Edit the report</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 px-5">
        <div className="space-y-1.5">
          <Label htmlFor="report-title">Title</Label>
          <Input
            id="report-title"
            value={report.title}
            aria-invalid={!report.title.trim()}
            onChange={(event) => onChange({ title: event.target.value })}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="report-description">Description</Label>
          <Textarea
            id="report-description"
            rows={2}
            value={report.description}
            onChange={(event) => onChange({ description: event.target.value })}
          />
        </div>
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <Label htmlFor="report-viewers">For viewers too</Label>
            <p className="text-xs text-muted-foreground">
              Once it is published, people who may not see rows see these numbers. A chart or a table can show the
              values of single rows.
            </p>
          </div>
          <Switch id="report-viewers" checked={report.viewers} onCheckedChange={(viewers) => onChange({ viewers })} />
        </div>
        <SendSettings to={report.send_to} onChange={(send_to) => onChange({ send_to })} />
      </CardContent>
      <div className="border-y">
        <Sortable ids={ids} onMove={(id, over) => move(ids.indexOf(id), ids.indexOf(over))}>
          {items.map((item, index) => {
            const Icon = item.kind === "figure" ? HashIcon : ICONS[item.type];
            const name = item.title || placeholder(item);
            return (
              <SortableRow
                key={ids[index]}
                id={ids[index] as number}
                className="flex items-start gap-2 border-b border-border/20 bg-card px-3 py-2.5 last:border-b-0"
              >
                <SortableGrip label={`Move ${name}`} className="h-9 w-5" />
                <Icon className="mt-2.5 size-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0 flex-1 space-y-1.5">
                  <Input
                    value={item.title ?? ""}
                    placeholder={placeholder(item)}
                    aria-label={`Title of item ${index + 1}`}
                    onChange={(event) => set(index, { title: event.target.value })}
                  />
                  {item.type === "text" && (
                    <Textarea
                      rows={4}
                      value={String(item.text ?? "")}
                      placeholder="Markdown"
                      aria-label={`Text of item ${index + 1}`}
                      onChange={(event) => set(index, { text: event.target.value })}
                    />
                  )}
                  <div className="flex items-center gap-2">
                    <Select value={widthOf(item)} onValueChange={(width) => set(index, { width: width as Width })}>
                      <SelectTrigger size="sm" className="flex-1" aria-label={`Width of item ${index + 1}`}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {Object.entries(WIDTHS).map(([value, label]) => (
                          <SelectItem key={value} value={value}>
                            {label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <IconButton label={`Remove ${name}`} onClick={() => onChange({ items: items.toSpliced(index, 1) })}>
                      <Trash2Icon />
                    </IconButton>
                  </div>
                  {item.type === "table" && (
                    <Collapsible>
                      <CollapsibleTrigger asChild>
                        <Button variant="ghost" size="sm" className="group/settings -ml-2">
                          <ChevronDownIcon className="transition-transform group-data-[state=open]/settings:rotate-180" />
                          Totals and colors
                        </Button>
                      </CollapsibleTrigger>
                      <CollapsibleContent>
                        <TableSettings
                          item={item}
                          columns={columnsOf(item) ?? []}
                          onChange={(change) => set(index, change)}
                        />
                      </CollapsibleContent>
                    </Collapsible>
                  )}
                </div>
              </SortableRow>
            );
          })}
        </Sortable>
        {items.length === 0 && (
          <p className="p-5 text-sm text-muted-foreground">
            Nothing yet. Charts and tables come from the page of a dataset and from the Query page, with{" "}
            <strong>Add to report</strong>.
          </p>
        )}
      </div>
      <CardContent className="px-5">
        <Button
          variant="outline"
          size="sm"
          onClick={() => onChange({ items: [...items, { type: "text", text: "New text" }] })}
        >
          <PlusIcon /> Add a text
        </Button>
      </CardContent>
    </Card>
  );
}
