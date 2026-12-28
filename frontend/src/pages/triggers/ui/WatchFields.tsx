import { useQuery } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { connectionListOptions } from "@/shared/api";
import { withForm } from "@/shared/form";
import { Code, Combobox } from "@/shared/kit";
import { Field, FieldLabel } from "@/shared/ui/field";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { type Draft, everyText, FRESH } from "../model/draft";
import { DatasetsField, type Target } from "./DatasetsField";

const INTERVALS = ["1m", "5m", "10m", "30m", "1h", "6h", "1d"];
/** These take no query. Most of them tell by themselves when a dataset has changed. */
const FILES = ["local", "s3", "gcs", "azure", "sftp", "iceberg", "rest"];

/** What a trigger looks at, and how often. */
export const WatchFields = withForm({
  defaultValues: FRESH,
  props: { targets: [] } as { targets: Target[] },
  render: function Render({ form, targets }) {
    const { path } = useEnvironment();
    const { data } = useQuery(connectionListOptions({ path }));
    const databases = (data?.connections ?? []).flatMap(({ name, bindings }) => {
      const type = bindings.find((binding) => binding.kind === "prod")?.type;
      return type && !FILES.includes(type) ? [{ value: name, hint: type }] : [];
    });
    return (
      <>
        <form.Field name="subject">
          {(field) => (
            <Field>
              <FieldLabel>Look at</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                size="sm"
                value={field.state.value}
                onValueChange={(subject) => subject && field.handleChange(subject as Draft["subject"])}
              >
                <ToggleGroupItem value="datasets">Files and tables</ToggleGroupItem>
                <ToggleGroupItem value="query">A query</ToggleGroupItem>
              </ToggleGroup>
            </Field>
          )}
        </form.Field>
        <form.Subscribe selector={(state) => state.values.subject}>
          {(subject) =>
            subject === "datasets" ? (
              <form.Field name="datasets">
                {(field) => (
                  <DatasetsField
                    label="Datasets to watch"
                    description="Files, Delta tables and Iceberg tables that the project reads. For a table of a database, use a query."
                    targets={targets.filter((target) => target.read)}
                    value={field.state.value}
                    onChange={field.handleChange}
                  />
                )}
              </form.Field>
            ) : (
              <>
                <form.Field name="connection">
                  {(field) => (
                    <Field>
                      <FieldLabel>Database</FieldLabel>
                      <Combobox
                        label="Database"
                        value={field.state.value}
                        onChange={field.handleChange}
                        options={databases}
                        placeholder="Choose a connection"
                      />
                    </Field>
                  )}
                </form.Field>
                <form.AppField name="query">
                  {(field) => (
                    <field.TextAreaField
                      id="watch-query"
                      label="Query"
                      description={
                        <>
                          The trigger starts when the result is another one. The datasets that it reads need{" "}
                          <Code>refresh: always</Code>.
                        </>
                      }
                      className="font-mono text-xs"
                      placeholder="SELECT MAX(updated_at) FROM orders"
                    />
                  )}
                </form.AppField>
              </>
            )
          }
        </form.Subscribe>
        <form.AppField name="every">
          {(field) => (
            <field.SelectField
              id="watch-every"
              label="How often"
              description="Files count as changed once they look the same twice, a minute apart. So nobody is still writing."
              options={[...new Set([...INTERVALS, field.state.value])].map((value) => ({
                value,
                label: everyText(value),
              }))}
            />
          )}
        </form.AppField>
      </>
    );
  },
});
