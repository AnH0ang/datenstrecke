import { type Appearance, setAppearance, useAppearance } from "@/shared/lib/appearance";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import type { Option } from "../model/options";

type Props<Key extends keyof Appearance> = { setting: Key; options: Option<Key>[]; "aria-labelledby": string };

/** A choice between a few steps. */
export function Segments<Key extends keyof Appearance>({ setting, options, ...label }: Props<Key>) {
  const chosen = useAppearance((state) => state[setting]);
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      value={chosen}
      onValueChange={(value) => value && setAppearance({ [setting]: value })}
      {...label}
    >
      {options.map(({ value, title }) => (
        <ToggleGroupItem key={value} value={value} className="px-2 sm:px-3">
          {title}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
