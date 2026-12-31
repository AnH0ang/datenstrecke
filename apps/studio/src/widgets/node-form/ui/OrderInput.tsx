import { t } from "@lingui/core/macro";
import { ArrowDownIcon, ArrowUpIcon } from "lucide-react";

import { Button } from "@datenstrecke/ui/components/button";

import type { ColumnInfo } from "../model/context";
import { ColumnSelect, Rows } from "./inputs";

const TERM = /^\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(?:FIRST|LAST))?\s*$/i;

/** Columns to sort by, each with its direction. */
export function OrderInput({
  value,
  onChange,
  columns,
  disabled,
}: {
  value: string[];
  onChange: (value: string[]) => void;
  columns: ColumnInfo[];
  disabled?: boolean | undefined;
}) {
  return (
    <Rows
      entries={value.map((term): [string, boolean] => {
        const [, column = term, down] = TERM.exec(term) ?? [];
        return [column, down?.toUpperCase() === "DESC"];
      })}
      onChange={(entries) => onChange(entries.map(([column, down]) => (down ? `${column} DESC NULLS LAST` : column)))}
      add={t`Add a column`}
      fresh={() => [columns[0]?.name ?? "", false]}
      disabled={disabled}
      row={([column, down], update) => (
        <>
          <ColumnSelect
            value={column}
            onChange={(next) => update([next, down])}
            columns={columns}
            disabled={disabled}
          />
          <Button
            type="button"
            variant="outline"
            className="w-36 shrink-0 font-normal"
            disabled={disabled ?? false}
            onClick={() => update([column, !down])}
          >
            {down ? <ArrowDownIcon /> : <ArrowUpIcon />} {down ? t`Descending` : t`Ascending`}
          </Button>
        </>
      )}
    />
  );
}
