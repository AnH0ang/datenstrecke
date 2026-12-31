import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ColumnsIcon } from "lucide-react";
import { useState } from "react";

import { Sortable, SortableGrip, SortableRow } from "@/shared/kit";
import type { Grid } from "@/shared/lib/arrow";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Input } from "@datenstrecke/ui/components/input";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";

import { columnsOrder, type View } from "../model/view";

/** Which columns of the preview are shown, and in which order. */
export function ColumnsMenu({
  columns,
  view,
  onChange,
}: {
  columns: Grid["columns"];
  view: View;
  onChange: (view: View) => void;
}) {
  const [text, setText] = useState("");
  const types = Object.fromEntries(columns.map((column) => [column.name, column.type]));
  const names = columnsOrder(Object.keys(types), view.order);
  const found = names.filter((name) => name.toLowerCase().includes(text.trim().toLowerCase()));
  const hidden = names.filter((name) => view.hidden.includes(name));
  const show = (some: string[], shown: boolean) =>
    onChange({
      ...view,
      hidden: [...view.hidden.filter((name) => !some.includes(name)), ...(shown ? [] : some)],
    });
  const move = (name: string, over: string) => {
    const rest = names.filter((other) => other !== name);
    const down = names.indexOf(over) > names.indexOf(name);
    rest.splice(rest.indexOf(over) + (down ? 1 : 0), 0, name);
    onChange({ ...view, order: rest });
  };
  return (
    <Popover onOpenChange={() => setText("")}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="xs">
          <ColumnsIcon /> <Trans>Columns</Trans>
          {hidden.length > 0 && ` ${names.length - hidden.length}/${names.length}`}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 space-y-2 p-3">
        <Input
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={t`Find a column…`}
          aria-label={t`Find a column`}
          className="h-8"
        />
        <div className="flex gap-2">
          <Button variant="outline" size="xs" onClick={() => show(found, true)}>
            {text ? t`Show these` : t`Show all`}
          </Button>
          <Button variant="outline" size="xs" onClick={() => show(found, false)}>
            {text ? t`Hide these` : t`Hide all`}
          </Button>
          {view.order.length > 0 && (
            <Button variant="outline" size="xs" onClick={() => onChange({ ...view, order: [] })}>
              <Trans>Original order</Trans>
            </Button>
          )}
        </div>
        <div className="max-h-72 overflow-auto">
          <Sortable ids={found} onMove={move}>
            {found.map((name) => (
              <SortableRow key={name} id={name} className="flex items-center gap-2 bg-popover py-1">
                <SortableGrip label={t`Move ${name}`} className="size-5" />
                <label className="flex min-w-0 flex-1 items-center gap-2 text-sm">
                  <Checkbox
                    checked={!view.hidden.includes(name)}
                    onCheckedChange={(checked) => show([name], checked === true)}
                  />
                  <span className="truncate font-mono text-[0.8125rem]">{name}</span>
                  <span className="ml-auto shrink-0 text-xs text-muted-foreground">{types[name]}</span>
                </label>
              </SortableRow>
            ))}
          </Sortable>
          {found.length === 0 && (
            <p className="py-2 text-sm text-muted-foreground">
              <Trans>No such column</Trans>
            </p>
          )}
        </div>
        <p className="text-xs text-muted-foreground">
          <Trans>This changes what you see here, not the data.</Trans>
        </p>
      </PopoverContent>
    </Popover>
  );
}
