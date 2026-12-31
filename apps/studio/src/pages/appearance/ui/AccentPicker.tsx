import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CheckIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { Code } from "@/shared/kit";
import { hexTyped, readable, setAppearance, useAppearance } from "@/shared/lib/appearance";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { ACCENTS } from "../model/options";

/** Any other colour: the picker of the browser, and its code for whoever knows it. */
function OwnAccent() {
  const accent = useAppearance((state) => state.accent);
  const [typed, setTyped] = useState(accent);
  useEffect(() => setTyped(accent), [accent]);
  const change = (text: string) => {
    setTyped(text);
    const hex = hexTyped(text);
    if (hex) setAppearance({ accent: hex });
  };
  return (
    <InputGroup className="w-34">
      <InputGroupAddon>
        <input
          type="color"
          aria-label={t`Pick your own accent`}
          value={accent}
          onChange={(event) => change(event.target.value)}
          className="size-5 cursor-pointer appearance-none rounded-full border bg-transparent p-0 [&::-moz-color-swatch]:rounded-full [&::-moz-color-swatch]:border-0 [&::-webkit-color-swatch]:rounded-full [&::-webkit-color-swatch]:border-0 [&::-webkit-color-swatch-wrapper]:p-0"
        />
      </InputGroupAddon>
      <InputGroupInput
        aria-label={t`Code of the accent`}
        value={typed}
        onChange={(event) => change(event.target.value)}
        // What is not a colour yet has changed nothing.
        onBlur={() => setTyped(accent)}
        aria-invalid={hexTyped(typed) === null}
        spellCheck={false}
        maxLength={7}
        className="font-mono text-[0.8125rem]"
      />
    </InputGroup>
  );
}

export function AccentPicker(label: { "aria-labelledby": string }) {
  const accent = useAppearance((state) => state.accent);
  const shown = readable(accent);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <ToggleGroup
          type="single"
          spacing={2}
          className="flex-wrap"
          value={accent}
          onValueChange={(value) => value && setAppearance({ accent: value })}
          {...label}
        >
          {ACCENTS.map(({ value, title }) => (
            <ToggleGroupItem
              key={value}
              value={value}
              aria-label={title}
              title={title}
              className="group size-9 rounded-full border-border p-0"
              style={{ backgroundColor: value }}
            >
              <CheckIcon className="hidden text-ink group-data-[state=on]:block" strokeWidth={3} />
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <OwnAccent />
      </div>
      {shown !== accent && (
        <p className="text-sm text-muted-foreground" role="status">
          <Trans>
            Shown as <Code>{shown}</Code>, so that the dark text on it can be read.
          </Trans>
        </p>
      )}
    </div>
  );
}
