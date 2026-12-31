import type { ReactNode } from "react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";

import { useFieldContext } from "./contexts";
import { FieldFrame, type FrameProps } from "./FieldFrame";

type Props = FrameProps & {
  options: { value: string; label: ReactNode }[];
  /** What counts as long as nothing is chosen. */
  fallback?: string | undefined;
};

/** One of a few values. */
export function SelectField({ options, fallback = "", ...frame }: Props) {
  const field = useFieldContext<string | undefined>();
  const problem = (field.state.meta.errors[0] as string | undefined) ?? frame.error;
  return (
    <FieldFrame {...frame} error={problem}>
      <Select value={field.state.value || fallback} onValueChange={(value) => field.handleChange(value)}>
        <SelectTrigger id={frame.id} aria-invalid={Boolean(problem)}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map(({ value, label }) => (
            <SelectItem key={value} value={value}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </FieldFrame>
  );
}
