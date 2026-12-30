import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import type { Value } from "@/entities/flow";

import type { ColumnInfo } from "../model/context";
import { ColumnsSelect, TextInput, valueParse, valueShow } from "./inputs";

type Props = {
  value: unknown;
  set: (value: unknown) => void;
  columns: ColumnInfo[];
  disabled?: boolean | undefined;
  id: string;
};

/** Which groups are compared, and which prediction is good to get. */
export function FairnessField({ value, set, columns, disabled, id }: Props) {
  const { columns: chosen = [], ...rest } = (value ?? {}) as Value & { columns?: string[] };
  return (
    <div className="space-y-2">
      <ColumnsSelect
        id={id}
        value={chosen}
        onChange={(next) => set(next.length ? { ...rest, columns: next } : undefined)}
        columns={columns}
        disabled={disabled}
      />
      {chosen.length > 0 && (
        <div className="flex items-center gap-2 text-sm">
          <span className="shrink-0">
            <Trans>The outcome</Trans>
          </span>
          <TextInput
            value={valueShow(rest.outcome)}
            onCommit={(next) => set(next === "" ? { columns: chosen } : { columns: chosen, outcome: valueParse(next) })}
            placeholder={t`the second class`}
            aria-label={t`Outcome`}
            disabled={disabled}
          />
        </div>
      )}
    </div>
  );
}
