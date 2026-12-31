import { Trans } from "@lingui/react/macro";
import { ChevronRightIcon } from "lucide-react";

import { isNumber, type Param, paramProblem } from "@/entities/flow";
import { withForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";
import { FieldGroup } from "@datenstrecke/ui/components/field";

import { FRESH } from "../model/draft";

/** The parameters of the project, with the values that only this trigger uses. */
export const ParamFields = withForm({
  defaultValues: FRESH,
  props: { known: {} } as { known: Record<string, Param> },
  render: ({ form, known }) => (
    <Collapsible defaultOpen={Object.keys(form.state.values.params).length > 0}>
      <CollapsibleTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="-ml-2 text-muted-foreground [&[data-state=open]>svg]:rotate-90"
        >
          <ChevronRightIcon className="transition-transform" /> <Trans>Parameters</Trans>
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <FieldGroup className="gap-4 pt-3 pb-1">
          {Object.entries(known).map(([name, param]) => (
            <form.AppField key={name} name={`params.${name}`}>
              {(field) => (
                <field.TextField
                  id={`param-${name}`}
                  label={<span className="font-mono text-[0.8125rem]">{name}</span>}
                  description={param.description ?? ""}
                  error={paramProblem(param.type, field.state.value ?? "")}
                  type={param.type === "date" ? "date" : isNumber(param.type) ? "number" : "text"}
                  step="any"
                  placeholder={String(param.default)}
                />
              )}
            </form.AppField>
          ))}
        </FieldGroup>
      </CollapsibleContent>
    </Collapsible>
  ),
});
