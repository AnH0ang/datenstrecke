import { t } from "@lingui/core/macro";
import { XIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Combobox } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Field, FieldDescription, FieldLabel } from "@datenstrecke/ui/components/field";

/** A dataset that a trigger can build or watch. */
export type Target = { name: string; kind: string; read: boolean };

type Props = {
  label: string;
  description: ReactNode;
  targets: Target[];
  value: string[];
  onChange: (value: string[]) => void;
};

/** Several datasets, each with a button that takes it away again. */
export const DatasetsField = ({ label, description, targets, value, onChange }: Props) => (
  <Field>
    <FieldLabel>{label}</FieldLabel>
    {value.length > 0 && (
      <div className="flex flex-wrap gap-1.5">
        {value.map((name) => (
          <Badge key={name} variant="secondary" className="gap-1 font-mono font-normal">
            {name}
            <button
              type="button"
              aria-label={t`Remove ${name}`}
              onClick={() => onChange(value.filter((item) => item !== name))}
            >
              <XIcon className="size-3" />
            </button>
          </Badge>
        ))}
      </div>
    )}
    <Combobox
      value=""
      label={label}
      onChange={(name) => onChange([...new Set([...value, name])])}
      options={targets
        .filter((target) => !value.includes(target.name))
        .map((target) => ({ value: target.name, hint: target.kind }))}
      placeholder={t`Add a dataset`}
    />
    <FieldDescription>{description}</FieldDescription>
  </Field>
);
