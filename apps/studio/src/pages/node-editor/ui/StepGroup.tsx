import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronDownIcon, ChevronRightIcon, EllipsisIcon } from "lucide-react";
import type { ReactNode } from "react";

import { IconButton } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";

import type { Steps } from "../model/use-steps";
import { StepActions } from "./StepActions";

/** A frame around steps that belong together. Collapsed, only its name is left. */
export function StepGroup({
  steps,
  name,
  indexes,
  broken,
  collapsed,
  locked,
  onCollapse,
  onGroup,
  children,
}: {
  steps: Steps;
  name: string;
  indexes: number[];
  broken: boolean;
  collapsed: boolean;
  locked: boolean;
  onCollapse: () => void;
  onGroup: (indexes: number[]) => void;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={t`Group ${name}`}
      data-current={(collapsed && indexes.includes(steps.at)) || undefined}
      className="space-y-2 rounded-lg border border-dashed bg-secondary/60 p-2 pt-1 data-current:on-main"
    >
      <div className="flex items-center gap-1">
        <IconButton
          size="icon-xs"
          label={collapsed ? t`Show the steps of ${name}` : t`Collapse ${name}`}
          aria-expanded={!collapsed}
          onClick={onCollapse}
        >
          {collapsed ? <ChevronRightIcon /> : <ChevronDownIcon />}
        </IconButton>
        <span className="min-w-0 truncate font-mono text-xs font-bold">{name}</span>
        <span className="shrink-0 text-xs text-muted-foreground">
          {plural(indexes.length, { one: "# step", other: "# steps" })}
        </span>
        {collapsed && broken && (
          <Badge variant="destructive">
            <Trans>error</Trans>
          </Badge>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-xs" aria-label={t`More for the group ${name}`} className="ml-auto">
              <EllipsisIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="min-w-44">
            <DropdownMenuItem onSelect={() => steps.pick(indexes)}>
              <Trans>Pick its steps</Trans>
            </DropdownMenuItem>
            <StepActions steps={steps} indexes={indexes} locked={locked} onGroup={onGroup} />
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      {!collapsed && children}
    </section>
  );
}
