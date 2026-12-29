import { withForm } from "@/shared/form";
import { Checkbox } from "@/shared/ui/checkbox";
import { Field, FieldContent, FieldDescription, FieldLabel, FieldLegend, FieldSet } from "@/shared/ui/field";

import { FRESH } from "../model/draft";

/** Which projects may use a shared connection. */
export const LendingFields = withForm({
  defaultValues: FRESH,
  props: { projects: [] } as { projects: string[] },
  render: ({ form, projects }) => (
    <FieldSet className="gap-3">
      <FieldLegend variant="label" className="font-bold">
        Who may use it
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
              <FieldLabel htmlFor="lent-everywhere">Every project</FieldLabel>
              <FieldDescription>Also the ones that somebody creates later.</FieldDescription>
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
                  {projects.length === 0 && <p className="text-sm text-muted-foreground">There is no project yet.</p>}
                </div>
              )}
            </form.Field>
          )
        }
      </form.Subscribe>
    </FieldSet>
  ),
});
