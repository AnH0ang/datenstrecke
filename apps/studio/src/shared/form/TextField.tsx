import type { ComponentProps } from "react";

import { Input } from "@datenstrecke/ui/components/input";

import { useFieldContext } from "./contexts";
import { FieldFrame, type FrameProps } from "./FieldFrame";

type Props = FrameProps & Omit<ComponentProps<typeof Input>, keyof FrameProps | "value" | "onChange">;

/** One line of text, also as a password, a number or a date. */
export function TextField({ label, description, error, ...input }: Props) {
  // A field of a record has no value before it is filled in.
  const field = useFieldContext<string | undefined>();
  // The field is not told when it is left, because it would drop the errors of the last submit then.
  const problem = (field.state.meta.errors[0] as string | undefined) ?? error;
  return (
    <FieldFrame id={input.id} label={label} description={description} error={problem}>
      <Input
        aria-invalid={Boolean(problem)}
        {...input}
        value={field.state.value ?? ""}
        onChange={(event) => field.handleChange(event.target.value)}
      />
    </FieldFrame>
  );
}
