import { Trans } from "@lingui/react/macro";
import { ClipboardCopyIcon } from "lucide-react";

import type { Value } from "@/entities/flow";
import { DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator } from "@datenstrecke/ui/components/dropdown-menu";
import type { PickedCell } from "@/widgets/data-table";
import { opSummary } from "@/widgets/node-form";

import { valueSteps } from "../model/column-steps";
import { MenuAt } from "./MenuAt";

/** The steps that start from the value of a cell. It opens where the cell is. */
export function CellMenu({
  cell,
  type,
  onPick,
  onClose,
}: {
  cell: PickedCell | null;
  /** The type of the column as Polars writes it. The rows only know a shorter one. */
  type: string;
  onPick: (op: Value) => void;
  onClose: () => void;
}) {
  if (!cell) return null;
  const starts = valueSteps(cell.column, type, cell.value);
  return (
    <MenuAt at={cell.at} onClose={onClose}>
      <DropdownMenuLabel className="truncate font-mono text-[0.8125rem]">
        {cell.column}: {cell.value === null ? "null" : String(cell.value)}
      </DropdownMenuLabel>
      {starts.map((item) => (
        <DropdownMenuItem key={item.title} onSelect={() => onPick(item.op)}>
          <span className="min-w-0">
            <span className="block">{item.title}</span>
            {typeof item.op.filter === "string" && (
              <span className="block truncate font-mono text-xs text-muted-foreground">{opSummary(item.op)}</span>
            )}
          </span>
        </DropdownMenuItem>
      ))}
      {cell.value !== null && (
        <>
          {starts.length > 0 && <DropdownMenuSeparator />}
          <DropdownMenuItem onSelect={() => void navigator.clipboard.writeText(String(cell.value))}>
            <ClipboardCopyIcon /> <Trans>Copy the value</Trans>
          </DropdownMenuItem>
        </>
      )}
    </MenuAt>
  );
}
