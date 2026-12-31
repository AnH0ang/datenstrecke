import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ListFilterIcon } from "lucide-react";
import { useId } from "react";

import type { ReportFilter, ReportItem } from "@/entities/report";
import { Combobox } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Input } from "@datenstrecke/ui/components/input";
import { Label } from "@datenstrecke/ui/components/label";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

import { useColumns } from "../model/use-columns";

type Props = {
  filters: ReportFilter[];
  items: ReportItem[];
  /** The filter that is being changed, by its place. */
  open: number | null;
  onOpen: (at: number | null) => void;
  onChange: (filters: ReportFilter[], about: string) => void;
};

/** The filters of the report, where its readers find them. */
export function FilterEditor({ filters, items, open, onOpen, onChange }: Props) {
  if (!filters.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t`Filters for readers`}>
      {filters.map((filter, at) => (
        <Popover
          // A filter has no name of its own, and only its place tells it from the others.
          key={at}
          open={open === at}
          onOpenChange={(next) => {
            onOpen(next ? at : null);
            // One without a column is no filter.
            if (!next && !filter.column) onChange(filters.toSpliced(at, 1), "");
          }}
        >
          <PopoverTrigger asChild>
            <Button variant="outline" size="sm" className="border-dashed">
              <ListFilterIcon /> {filter.label || filter.column || t`New filter`}
            </Button>
          </PopoverTrigger>
          <PopoverContent
            align="start"
            className="w-72"
            // The menu that added the filter still closes, and takes the focus for a moment.
            onFocusOutside={(event) => event.preventDefault()}
          >
            <FilterForm
              filter={filter}
              items={items}
              taken={filters.map(({ column }) => column)}
              onChange={(change, about) => onChange(filters.with(at, { ...filter, ...change }), about)}
              onRemove={() => {
                onOpen(null);
                onChange(filters.toSpliced(at, 1), "");
              }}
            />
          </PopoverContent>
        </Popover>
      ))}
    </div>
  );
}

type FormProps = {
  filter: ReportFilter;
  items: ReportItem[];
  taken: string[];
  onChange: (change: Partial<ReportFilter>, about: string) => void;
  onRemove: () => void;
};

function FilterForm({ filter, items, taken, onChange, onRemove }: FormProps) {
  const id = useId();
  const { columns, pending } = useColumns(items);
  const free = columns.filter(({ name }) => name === filter.column || !taken.includes(name));
  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-column`}>
          <Trans>Column</Trans>
        </Label>
        <Combobox
          id={`${id}-column`}
          value={filter.column}
          placeholder={pending ? t`Reading the columns…` : t`Choose a column`}
          options={free.map(({ name, type }) => ({ value: name, hint: type }))}
          onChange={(column) => onChange({ column }, "")}
        />
        <p className="text-xs text-muted-foreground">
          <Trans>
            It counts for every chart and table that has this column. The others say that they are not filtered.
          </Trans>
        </p>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-label`}>
          <Trans>Name</Trans>
        </Label>
        <Input
          id={`${id}-label`}
          value={filter.label ?? ""}
          placeholder={filter.column || t`As the column`}
          onChange={(event) => onChange({ label: event.target.value }, `filter ${filter.column}`)}
        />
      </div>
      <Button variant="outline" size="sm" onClick={onRemove}>
        <Trans>Remove the filter</Trans>
      </Button>
    </div>
  );
}
