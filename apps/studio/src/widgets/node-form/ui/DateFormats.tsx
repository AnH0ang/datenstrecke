import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { SparklesIcon } from "lucide-react";

import { Button } from "@datenstrecke/ui/components/button";

import { dateRead, formatsDetect } from "../model/dates";
import { useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { Rows, TextInput } from "./inputs";

type Props = {
  /** The column whose values show which formats there are. */
  column: string;
  value: string[];
  onChange: (formats: string[], to?: string) => void;
};

/** The formats of dates in a text column. What the values look like is found in a sample. */
export function DateFormats({ column, value, onChange }: Props) {
  const { disabled } = useStep();
  const { values, isFetching } = useColumnValues(column, 200);
  const texts = values.map((item) => item.value);
  // Only what no chosen format can read yet needs another one.
  const open = texts.filter((text) => !value.some((format) => dateRead(text, format) !== null));
  const readings = formatsDetect(open);
  return (
    <div className="space-y-2">
      <Rows
        entries={value.map((format): [string, null] => [format, null])}
        onChange={(entries) => onChange(entries.map(([format]) => format))}
        add={t`Add a format`}
        fresh={() => ["%Y-%m-%d", null]}
        disabled={disabled}
        row={([format], update) => (
          <>
            <TextInput
              value={format}
              onCommit={(next) => update([next, null])}
              placeholder="%d.%m.%Y"
              aria-label={t`Format`}
              disabled={disabled}
            />
            <span className="flex h-9 w-48 shrink-0 items-center truncate text-sm text-muted-foreground">
              {texts.map((text) => dateRead(text, format)).find((date) => date !== null) ?? ""}
            </span>
          </>
        )}
      />
      {!disabled && readings.length > 0 && (
        <div className="space-y-1">
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <SparklesIcon className="size-3.5" />
            {value.length ? t`Formats for the values that are left:` : t`Formats that fit the values:`}
          </p>
          <div className="flex flex-wrap gap-2">
            {readings.map((item) => (
              <Button
                key={item.format}
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => onChange([...value.filter(Boolean), item.format], item.to)}
              >
                <span className="font-mono text-[0.8125rem]">{item.format}</span>
                <span className="text-xs text-muted-foreground">
                  <Trans>
                    {item.text} is {item.date} · {item.hits} of {texts.length}
                  </Trans>
                </span>
              </Button>
            ))}
          </div>
        </div>
      )}
      {column && !isFetching && open.length > 0 && readings.length === 0 && (
        <p className="text-sm text-muted-foreground">
          <Trans>
            {open.length} of {texts.length} values fit no format and become null, such as{" "}
            <span className="font-mono text-[0.8125rem]">{open[0]}</span>
          </Trans>
        </p>
      )}
    </div>
  );
}
