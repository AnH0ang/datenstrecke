import type { ReactNode } from "react";

import { Field, FieldDescription, FieldError, FieldLabel } from "@datenstrecke/ui/components/field";

export type FrameProps = {
  id: string;
  label: ReactNode;
  description?: ReactNode;
  /** What the server said about the value. A check of the form comes before it. */
  error?: string | undefined;
};

/** The label of a control above it, and its problem or its description below. */
export const FieldFrame = ({ id, label, description, error, children }: FrameProps & { children: ReactNode }) => (
  <Field data-invalid={Boolean(error)}>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    {children}
    {error ? <FieldError>{error}</FieldError> : description && <FieldDescription>{description}</FieldDescription>}
  </Field>
);
