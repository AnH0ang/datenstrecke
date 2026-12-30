import { createFormHook } from "@tanstack/react-form";

import { CheckField } from "./CheckField";
import { fieldContext, formContext } from "./contexts";
import { PairsField } from "./PairsField";
import { SelectField } from "./SelectField";
import { TextAreaField } from "./TextAreaField";
import { TextField } from "./TextField";

/** The hook of every form. `form.AppField` has the fields below, and `form.Field` takes any other control. */
export const { useAppForm, withForm } = createFormHook({
  fieldComponents: { CheckField, PairsField, SelectField, TextAreaField, TextField },
  formComponents: {},
  fieldContext,
  formContext,
});
