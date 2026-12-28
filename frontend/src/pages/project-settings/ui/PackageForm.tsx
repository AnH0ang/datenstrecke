import { useMutation } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { errorCode, errorText, packageSetMutation } from "@/shared/api";
import { Form, required, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { FieldGroup } from "@/shared/ui/field";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/shared/ui/sheet";

export type PackageDraft = { known: boolean; engine: boolean; name: string; version: string; extras: string };

/** Adds a package, or changes its version and its extras. A worker does the rest. */
export function PackageForm({
  draft: { known, engine, ...values },
  onStart,
  onClose,
}: {
  draft: PackageDraft;
  onStart: () => void;
  onClose: () => void;
}) {
  const { path, branch } = useEnvironment();
  const save = useMutation({
    ...packageSetMutation(),
    onSuccess: () => {
      onClose();
      onStart();
    },
  });
  const form = useAppForm({
    defaultValues: values,
    onSubmit: ({ value: { name, version, extras } }) =>
      save.mutate({
        path,
        body: {
          branch,
          name: name.trim(),
          version: engine ? "" : version.trim(),
          extras: extras
            .split(",")
            .map((extra) => extra.trim())
            .filter(Boolean),
        },
      }),
  });
  /** The server says which of the fields is wrong. What belongs to none of them stands at the name. */
  const problem = (field: "version" | "extras" | "name") => {
    if (!save.isError) return undefined;
    const code = errorCode(save.error);
    const at = code === "package_version" ? "version" : code === "package_extra" ? "extras" : "name";
    return at === field ? errorText(save.error) : undefined;
  };
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{known ? `Change ${values.name}` : "Add a package"}</SheetTitle>
        <SheetDescription>
          A worker finds versions that fit together and installs them. Only when that works, it commits them to{" "}
          <Name>{branch}</Name>.
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: required }}>
          {(field) => (
            <field.TextField
              id="package-name"
              label="Name"
              description="As on PyPI, or on the package index of the project."
              error={problem("name")}
              disabled={known}
              autoFocus={!known}
              autoComplete="off"
              spellCheck={false}
              className="font-mono"
              placeholder="holidays"
            />
          )}
        </form.AppField>
        {!engine && (
          <form.AppField name="version">
            {(field) => (
              <field.TextField
                id="package-version"
                label="Version"
                description={
                  <>
                    One version, such as <Name>2.1</Name>, or a range, such as <Name>{">=2,<3"}</Name>. Empty takes the
                    newest one that fits.
                  </>
                }
                error={problem("version")}
                autoFocus={known}
                autoComplete="off"
                spellCheck={false}
                className="font-mono"
                placeholder="Newest"
              />
            )}
          </form.AppField>
        )}
        <form.AppField name="extras">
          {(field) => (
            <field.TextField
              id="package-extras"
              label="Extras"
              description={
                engine ? (
                  <>
                    What the project uses of datenstrecke, such as <Name>ml</Name> or the driver of a connection, such
                    as <Name>snowflake</Name>. Its version comes from the server.
                  </>
                ) : (
                  "Optional parts of the package, with commas between them."
                )
              }
              error={problem("extras")}
              autoComplete="off"
              spellCheck={false}
              className="font-mono"
              placeholder="None"
            />
          )}
        </form.AppField>
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={save.isPending}>
          {known ? "Change package" : "Add package"}
        </Button>
      </SheetFooter>
    </Form>
  );
}
