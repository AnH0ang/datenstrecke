import { Trans } from "@lingui/react/macro";

import { withForm } from "@/shared/form";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@datenstrecke/ui/components/field";

import { FRESH } from "../model/draft";

/** Which projects may use a shared connection. */
export const LendingFields = withForm({
  defaultValues: FRESH,
  props: { projects: [] } as { projects: string[] },
  render: ({ form, projects }) => (
    <FieldSet className="gap-3">
      <FieldLegend variant="label" className="font-bold">
        <Trans>Who may use it</Trans>
      </FieldLegend>
      <form.Field name="everywhere">
        {(field) => (
          <Field orientation="horizontal">
            <Checkbox
              id="lent-everywhere"
              checked={field.state.value}
              onCheckedChange={(on) => field.handleChange(on === true)}
            />
            <FieldContent>
              <FieldLabel htmlFor="lent-everywhere">
                <Trans>Every project</Trans>
              </FieldLabel>
              <FieldDescription>
                <Trans>Also the ones that somebody creates later.</Trans>
              </FieldDescription>
            </FieldContent>
          </Field>
        )}
      </form.Field>
      <form.Subscribe selector={({ values }) => values.everywhere}>
        {(everywhere) =>
          !everywhere && (
            <form.Field name="projects">
              {(field) => (
                <div className="grid max-h-48 gap-3 overflow-auto rounded-lg border p-3 sm:grid-cols-2">
                  {projects.map((project) => (
                    <Field key={project} orientation="horizontal">
                      <Checkbox
                        id={`lent-${project}`}
                        checked={field.state.value.includes(project)}
                        onCheckedChange={(on) =>
                          field.handleChange(
                            on === true
                              ? [...field.state.value, project]
                              : field.state.value.filter((item) => item !== project),
                          )
                        }
                      />
                      <FieldLabel htmlFor={`lent-${project}`} className="font-mono text-[0.8125rem] font-normal">
                        {project}
                      </FieldLabel>
                    </Field>
                  ))}
                  {projects.length === 0 && (
                    <p className="text-sm text-muted-foreground">
                      <Trans>There is no project yet.</Trans>
                    </p>
                  )}
                </div>
              )}
            </form.Field>
          )
        }
      </form.Subscribe>
    </FieldSet>
  ),
});
