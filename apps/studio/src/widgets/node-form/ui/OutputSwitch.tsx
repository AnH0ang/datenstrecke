import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useId } from "react";

import { DATA, nameFree } from "@/entities/flow";
import { Switch } from "@datenstrecke/ui/components/switch";

import { useStep } from "../model/step";
import { TextInput } from "./inputs";

/** Sends rows that a step leaves out to an output of their own. The dataset behind it comes and goes with it. */
export function OutputSwitch({
  label,
  port,
  start,
  onChange,
}: {
  label: string;
  port: string;
  /** What the output is called at first. */
  start: string;
  onChange: (port: string | undefined) => void;
}) {
  const { outputs, single, disabled } = useStep();
  const id = useId();
  const taken = [DATA, ...Object.keys(outputs)];
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-3 text-sm">
        <Switch
          id={id}
          checked={port !== ""}
          onCheckedChange={(on) => onChange(on ? nameFree(start, taken) : undefined)}
          disabled={disabled}
        />
        <label htmlFor={id}>{label}</label>
      </div>
      {port && (
        <div className="flex flex-wrap items-center gap-2 pl-12 text-sm text-muted-foreground">
          {!single && (
            <>
              <Trans>through the output</Trans>
              <TextInput
                className="w-36"
                value={port}
                onCommit={(next) => /^[a-z][a-z0-9_]*$/.test(next) && !taken.includes(next) && onChange(next)}
                aria-label={t`Name of the output`}
                disabled={disabled}
              />
            </>
          )}
          {outputs[port] && (
            <Trans>
              into the dataset <span className="font-mono text-[0.8125rem] text-foreground">{outputs[port]}</span>
            </Trans>
          )}
        </div>
      )}
    </div>
  );
}
