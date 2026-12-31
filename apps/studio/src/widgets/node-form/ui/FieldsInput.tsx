import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { SparklesIcon } from "lucide-react";

import { Button } from "@datenstrecke/ui/components/button";

import { fieldsInfer } from "../model/json";
import { useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { Combobox } from "@/shared/kit";
import { TYPES } from "../model/words";
import { Rows, TextInput, toMapping } from "./inputs";

type Props = { column: string; value: Record<string, string>; onChange: (fields: Record<string, string>) => void };

/** The fields of a JSON text with their types. They are found in some of its values. */
export function FieldsInput({ column, value, onChange }: Props) {
  const { columns, disabled } = useStep();
  const text = columns.find((item) => item.name === column)?.type === "String";
  const { values } = useColumnValues(text ? column : "", 200);
  const entries = Object.entries(value);
  const open = Object.entries(fieldsInfer(values.map((item) => item.value))).filter(([field]) => !(field in value));
  if (!text && column && entries.length === 0)
    return (
      <p className="text-sm text-muted-foreground">
        <Trans>This column has fields of its own. All of them become columns.</Trans>
      </p>
    );
  return (
    <div className="space-y-2">
      <Rows
        entries={entries}
        onChange={(next) => onChange(toMapping(next) as Record<string, string>)}
        add={t`Add a field`}
        fresh={() => open[0] ?? ["", "String"]}
        disabled={disabled}
        row={([field, type], update) => (
          <>
            <TextInput
              value={field}
              onCommit={(next) => update([next, type])}
              placeholder="address.city"
              aria-label={t`Field`}
              disabled={disabled}
            />
            <Combobox
              free
              value={type}
              onChange={(next) => update([field, next])}
              options={[...new Set([type, ...TYPES])].map((name) => ({ value: name }))}
              disabled={disabled}
            />
          </>
        )}
      />
      {!disabled && open.length > 0 && (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => onChange({ ...value, ...Object.fromEntries(open) })}
        >
          <SparklesIcon />{" "}
          {entries.length
            ? t`Take all ${open.length} other fields that were found`
            : t`Take all ${open.length} fields that were found`}
        </Button>
      )}
    </div>
  );
}
