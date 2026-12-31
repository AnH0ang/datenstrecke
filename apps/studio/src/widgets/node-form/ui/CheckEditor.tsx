import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PlusIcon, Trash2Icon } from "lucide-react";

import { checkKey, type Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { IconButton } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";

import { CHECKS, TOLERANT } from "../model/checks";
import type { ColumnInfo } from "../model/context";
import { CheckForm } from "./CheckForm";
import { CheckProposals } from "./CheckProposals";
import { Choice } from "./inputs";
import { cleaned } from "./LimitInput";
import { ToleranceInput } from "./ToleranceInput";

type Props = {
  /** The dataset. */
  node: string;
  checks: Value[];
  onChange: (checks: Value[]) => void;
  columns: ColumnInfo[];
  /** What the dataset holds. A model and an evaluation are checked by their metrics. */
  kind: string;
  errors: Diagnostic[];
  variables: string[];
  disabled?: boolean | undefined;
};

/** The checks of a dataset. This is the only place where they are edited. */
export function CheckEditor({ node, checks, onChange, columns, kind, errors, variables, disabled }: Props) {
  const measured = kind === "model" || kind === "evaluation";
  const offered = Object.entries(CHECKS).filter(([key, item]) =>
    measured ? item.models || key === "approval" : !item.models,
  );
  const replace = (index: number, check: Value) =>
    onChange(checks.map((item, at) => (at === index ? cleaned(check) : item)));

  return (
    <div className="space-y-4">
      {checks.length === 0 && (
        <p className="text-sm text-muted-foreground">
          <Trans>No checks yet. A check must pass before a new snapshot becomes current.</Trans>
        </p>
      )}
      {checks.map((check, index) => {
        const key = checkKey(check);
        const own = errors.filter((item) => item.field.startsWith(`checks.${index}`));
        return (
          <div key={index} className="space-y-2 rounded-lg border bg-secondary-background p-3">
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold" title={CHECKS[key]?.hint}>
                {CHECKS[key]?.title ?? key}
              </span>
              <Choice
                className="ml-auto h-8 w-32"
                value={textOf(check.severity, "error")}
                options={[
                  { value: "error", label: t`blocks` },
                  { value: "warn", label: t`only warns` },
                ]}
                onChange={(severity) =>
                  replace(index, { ...check, severity: severity === "warn" ? severity : undefined })
                }
                disabled={disabled}
              />
              {!disabled && (
                <IconButton
                  label={t`Remove the check`}
                  type="button"
                  onClick={() => onChange(checks.filter((_, at) => at !== index))}
                >
                  <Trash2Icon />
                </IconButton>
              )}
            </div>
            <CheckForm
              check={check}
              onChange={(value) => replace(index, { ...check, [key]: value })}
              node={node}
              columns={columns}
              kind={kind}
              variables={variables}
              disabled={disabled}
            />
            {TOLERANT.has(key) && (
              <ToleranceInput
                value={check.tolerance as Value | undefined}
                warns={check.severity === "warn"}
                onChange={(tolerance) => replace(index, { ...check, tolerance })}
                disabled={disabled}
              />
            )}
            {own.map((item) => (
              <p key={item.message} className="text-sm text-destructive-ink" role="alert">
                {item.message}
              </p>
            ))}
          </div>
        );
      })}
      {!disabled && (
        <div className="flex flex-wrap items-start gap-2">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button type="button" variant="outline" size="sm">
                <PlusIcon /> <Trans>Add check</Trans>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-72">
              {offered.map(([key, item]) => (
                <DropdownMenuItem key={key} onSelect={() => onChange([...checks, item.start])}>
                  <div>
                    <div>{item.title}</div>
                    <div className="text-xs text-muted-foreground">{item.hint}</div>
                  </div>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          {!measured && (
            <CheckProposals key={node} node={node} checks={checks} onAdd={(added) => onChange([...checks, ...added])} />
          )}
        </div>
      )}
    </div>
  );
}
