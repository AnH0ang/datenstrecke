import { t } from "@lingui/core/macro";
import { type ReactNode, useId } from "react";

import type { Diagnostic } from "@/shared/api";
import { Field, FieldDescription, FieldError, FieldLabel } from "@datenstrecke/ui/components/field";

type Props = {
  id?: string;
  label: string;
  hint?: string | undefined;
  required?: boolean;
  errors?: Diagnostic[] | undefined;
  children: ReactNode;
};

/** A label, a control, and the error of the check where the fix is. */
export function FieldRow({ id, label, hint, required, errors, children }: Props) {
  // Without the id of one control, the label names the group of controls.
  const labelId = useId();
  return (
    <Field
      data-invalid={Boolean(errors?.some((item) => item.severity === "error"))}
      {...(id ? {} : { "aria-labelledby": labelId })}
    >
      <FieldLabel id={labelId} {...(id ? { htmlFor: id } : {})}>
        {label}
        {required && (
          <span className="text-muted-foreground" title={t`Required`}>
            *
          </span>
        )}
      </FieldLabel>
      {children}
      {hint && !errors?.length && <FieldDescription>{hint}</FieldDescription>}
      {errors?.map((item) =>
        item.severity === "error" ? (
          <FieldError key={item.message}>{item.message}</FieldError>
        ) : (
          <p key={item.message} className="text-sm text-warning-ink">
            {item.message}
          </p>
        ),
      )}
    </Field>
  );
}
