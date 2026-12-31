import { Trans } from "@lingui/react/macro";
import { SparklesIcon } from "lucide-react";

import { Button } from "@datenstrecke/ui/components/button";

import { paramsFind } from "../model/address";
import { useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { ColumnsSelect } from "./inputs";

type Props = { column: string; value: string[]; onChange: (params: string[]) => void };

/** Parameters of web addresses. The ones that some values of the column have are suggested. */
export function ParamsInput({ column, value, onChange }: Props) {
  const { disabled } = useStep();
  const { values } = useColumnValues(column, 200);
  const found = paramsFind(values).filter((name) => !value.includes(name));
  return (
    <div className="space-y-2">
      <ColumnsSelect
        noun="parameter"
        value={value}
        onChange={onChange}
        columns={found.map((name) => ({ name, type: "" }))}
        disabled={disabled}
      />
      {!disabled && found.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <SparklesIcon className="size-3.5" /> <Trans>In the values:</Trans>
          {found.slice(0, 4).map((name) => (
            <Button
              key={name}
              type="button"
              variant="secondary"
              size="xs"
              className="font-mono"
              onClick={() => onChange([...value, name])}
            >
              {name}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}
