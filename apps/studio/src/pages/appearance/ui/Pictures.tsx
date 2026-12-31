import { cn } from "cn";
import type { ReactNode } from "react";

import { setAppearance, useAppearance } from "@/shared/lib/appearance";
import { Label } from "@datenstrecke/ui/components/label";
import { RadioGroup, RadioGroupItem } from "@datenstrecke/ui/components/radio-group";

import type { Option } from "../model/options";

type Props<Key extends "mode" | "palette" | "font" | "codeFont"> = {
  setting: Key;
  options: Option<Key>[];
  picture: (value: Option<Key>["value"]) => ReactNode;
  className?: string;
  "aria-labelledby": string;
};

/** A choice between things that a picture shows better than their names do. */
export function Pictures<Key extends "mode" | "palette" | "font" | "codeFont">({
  setting,
  options,
  picture,
  className,
  ...label
}: Props<Key>) {
  const chosen = useAppearance((state) => state[setting]);
  return (
    <RadioGroup
      value={chosen}
      onValueChange={(value) => setAppearance({ [setting]: value })}
      className={className}
      {...label}
    >
      {options.map(({ value, title }) => (
        <Label
          key={value}
          className="group flex-col items-stretch gap-2 text-xs font-medium has-data-[state=checked]:font-bold"
        >
          <span
            aria-hidden
            className={cn(
              "in-pixels block h-18 overflow-hidden rounded-lg border bg-background transition-shadow group-hover:shadow-sm",
              "group-has-data-[state=checked]:shadow-[0_0_0_3px_var(--main),0_0_0_5px_var(--border)]",
            )}
          >
            {picture(value)}
          </span>
          <span className="flex items-center gap-2">
            <RadioGroupItem value={value} />
            {title}
          </span>
        </Label>
      ))}
    </RadioGroup>
  );
}
