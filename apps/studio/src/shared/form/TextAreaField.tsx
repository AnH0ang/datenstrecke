import type { ComponentProps } from "react";

import { Textarea } from "@datenstrecke/ui/components/textarea";

import { useFieldContext } from "./contexts";
import { FieldFrame, type FrameProps } from "./FieldFrame";

type Props = FrameProps & Omit<ComponentProps<typeof Textarea>, keyof FrameProps | "value" | "onChange">;

/** Several lines of text. */
export function TextAreaField({ label, description, error, ...area }: Props) {
  // A field of a record has no value before it is filled in.
  const field = useFieldContext<string | undefined>();
  // The field is not told when it is left, because it would drop the errors of the last submit then.
  const problem = (field.state.meta.errors[0] as string | undefined) ?? error;
  return (
    <FieldFrame id={area.id} label={label} description={description} error={problem}>
      <Textarea
        aria-invalid={Boolean(problem)}
        {...area}
        value={field.state.value ?? ""}
        onChange={(event) => field.handleChange(event.target.value)}
      />
    </FieldFrame>
  );
}
