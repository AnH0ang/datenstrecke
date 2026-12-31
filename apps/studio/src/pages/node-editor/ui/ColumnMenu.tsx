import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon, SparklesIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { Value } from "@/entities/flow";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import type { ColumnHead } from "@/widgets/data-table";

import { columnSteps } from "../model/column-steps";

/** The header of a column with the steps that start from it. Those that fit what it holds come first. */
export function ColumnMenu({
  column,
  onPick,
  children,
}: {
  column: ColumnHead;
  onPick: (op: Value) => void;
  children: ReactNode;
}) {
  const fitting = column.profile?.suggestions ?? [];
  return (
    <div className="flex items-start gap-1">
      <div className="min-w-0 flex-1">{children}</div>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-xs"
            aria-label={
              fitting.length ? t`Steps for ${column.name}, ${fitting.length} suggested` : t`Steps for ${column.name}`
            }
          >
            {fitting.length ? <SparklesIcon /> : <PlusIcon />}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="max-w-80">
          {fitting.length > 0 && (
            <>
              <DropdownMenuLabel>
                <Trans>Suggested</Trans>
              </DropdownMenuLabel>
              {fitting.map((item) => (
                <DropdownMenuItem key={item.title} onSelect={() => onPick(item.op)}>
                  <SparklesIcon />
                  <span>
                    <span className="block">{item.title}</span>
                    <span className="block text-xs text-muted-foreground">{item.reason}</span>
                  </span>
                </DropdownMenuItem>
              ))}
              <DropdownMenuSeparator />
              <DropdownMenuLabel>
                <Trans>All</Trans>
              </DropdownMenuLabel>
            </>
          )}
          {columnSteps(column.name, column.type).map((item) => (
            <DropdownMenuItem key={item.title} onSelect={() => onPick(item.op)}>
              {item.title}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
