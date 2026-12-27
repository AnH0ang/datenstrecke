import { createFormHook } from "@tanstack/react-form";

import { fieldContext, formContext } from "./contexts";
import { TextAreaField } from "./TextAreaField";
import { TextField } from "./TextField";

/** The hook of every form. `form.AppField` has the fields below, and `form.Field` takes any other control. */
export const { useAppForm, withForm } = createFormHook({
  fieldComponents: { TextField, TextAreaField },
  formComponents: {},
  fieldContext,
  formContext,
});
