import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { CopyIcon } from "lucide-react";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldDescription, FieldLabel } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";

type Props = { id: string; label: string; text: string; description?: ReactNode };

/** A text to take along, such as an address with a secret in it. */
export const CopyField = ({ id, label, text, description }: Props) => (
  <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <div className="flex gap-2">
      <Input id={id} readOnly value={text} className="font-mono text-xs" onFocus={(event) => event.target.select()} />
      <Button
        type="button"
        variant="outline"
        aria-label={`Copy: ${label}`}
        onClick={() => {
          void navigator.clipboard.writeText(text);
          toast.success(t`Copied`);
        }}
      >
        <CopyIcon /> <Trans>Copy</Trans>
      </Button>
    </div>
    {description && <FieldDescription>{description}</FieldDescription>}
  </Field>
);
