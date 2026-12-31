import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";

import { type ColumnInfo, isNumber, isTime } from "../model/context";
import { Choice, ColumnsSelect, TextInput } from "./inputs";

/** Columns by their names, or by a rule that also reaches the ones that are added later. */
export type Chosen = string[] | { type?: string; name?: string; except?: string[] };

const TYPES: Record<string, { label: string; fits: (type: string) => boolean }> = {
  any: { label: t`of any type`, fits: () => true },
  number: { label: t`that hold numbers`, fits: isNumber },
  text: { label: t`that hold text`, fits: (type) => type === "String" },
  time: { label: t`that hold dates or times`, fits: isTime },
  boolean: { label: t`that hold true or false`, fits: (type) => type === "Boolean" },
};

/** The columns that a choice stands for right now. */
export function columnsChosen(chosen: Chosen, columns: ColumnInfo[]): string[] {
  if (Array.isArray(chosen)) return chosen;
  let named: RegExp;
  try {
    named = new RegExp(chosen.name ?? "");
  } catch {
    return [];
  }
  return columns
    .filter(({ name, type }) => TYPES[chosen.type ?? "any"]?.fits(type) && named.test(name))
    .map(({ name }) => name)
    .filter((name) => !chosen.except?.includes(name));
}

type Props = {
  value: unknown;
  onChange: (value: Chosen) => void;
  /** The columns to offer, such as only the numbers. */
  columns: ColumnInfo[];
  /** Every column before the step. A rule looks at all of them. */
  all: ColumnInfo[];
  disabled?: boolean | undefined;
};

export function ColumnsPick({ value, onChange, columns, all, disabled }: Props) {
  const rule = typeof value === "object" && value !== null && !Array.isArray(value);
  const chosen: Chosen = rule ? (value as Chosen) : Array.isArray(value) ? value.map(String) : [];
  const change = !disabled && (
    <Button
      type="button"
      variant="link"
      size="sm"
      className="h-auto justify-start p-0 text-muted-foreground"
      onClick={() => {
        if (rule) return onChange(columnsChosen(chosen, all));
        // Starts with the type that all chosen columns share, so that the rule means about the same.
        const types = columns.filter((column) => (chosen as string[]).includes(column.name));
        const shared = Object.keys(TYPES).find(
          (key) => key !== "any" && types.length > 0 && types.every((column) => TYPES[key]?.fits(column.type)),
        );
        return onChange(shared ? { type: shared } : { name: "" });
      }}
    >
      {rule ? t`Choose from a list instead` : t`Choose by type or name instead`}
    </Button>
  );
  if (Array.isArray(chosen))
    return (
      <div className="space-y-2">
        <ColumnsSelect value={chosen} onChange={onChange} columns={columns} disabled={disabled} />
        {change}
      </div>
    );
  const patch = (changes: Record<string, unknown>) =>
    onChange(Object.fromEntries(Object.entries({ ...chosen, ...changes }).filter(([, item]) => item !== undefined)));
  const fits = columnsChosen(chosen, all);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Trans>
          All columns
          <Choice
            className="w-52"
            value={textOf(chosen.type, "any")}
            options={Object.entries(TYPES).map(([key, { label }]) => ({ value: key, label }))}
            onChange={(next) => patch({ type: next === "any" ? undefined : next })}
            disabled={disabled}
          />
          with
          <TextInput
            className="w-40"
            value={chosen.name ?? ""}
            onCommit={(next) => patch({ name: next || undefined })}
            placeholder="^price_"
            aria-label={t`Pattern of the name`}
            disabled={disabled}
          />
          in the name
        </Trans>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Trans>except</Trans>
        <ColumnsSelect
          value={chosen.except ?? []}
          onChange={(next) => patch({ except: next.length ? next : undefined })}
          columns={all}
          disabled={disabled}
        />
      </div>
      <p className="text-sm text-muted-foreground">
        {fits.length ? (
          <Trans>
            Now: <span className="font-mono text-[0.8125rem]">{fits.join(", ")}</span>
          </Trans>
        ) : (
          t`No column fits right now`
        )}
      </p>
      {change}
    </div>
  );
}
