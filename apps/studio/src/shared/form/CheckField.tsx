import type { ReactNode } from "react";

import { Checkbox } from "@/shared/ui/checkbox";
import { Label } from "@/shared/ui/label";

import { useFieldContext } from "./contexts";

type Props = { label: string; description?: ReactNode };

/** Something to agree to, with what it means below. */
export function CheckField({ label, description }: Props) {
  const field = useFieldContext<boolean>();
  return (
    <Label className="items-start leading-snug font-normal">
      <Checkbox checked={field.state.value} onCheckedChange={(on) => field.handleChange(on === true)} />
      <span>
        {label}
        {description && <span className="block text-muted-foreground">{description}</span>}
      </span>
    </Label>
  );
}
