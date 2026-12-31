import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  errorText,
  type OrganizationGetOutput,
  organizationGetOptions,
  organizationLimitsSetMutation,
} from "@/shared/api";
import { type Check, Form, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@datenstrecke/ui/components/sheet";

type Name = keyof OrganizationGetOutput["limits"];

const FIELDS: { name: Name; label: string; whole: boolean }[] = [
  { name: "projects", label: t`Projects`, whole: true },
  { name: "steps", label: t`Steps at the same time`, whole: true },
  { name: "notebooks", label: t`Notebooks at the same time`, whole: true },
  { name: "memory_gb", label: t`Memory for a step, in GB`, whole: false },
  { name: "cpus", label: t`Processors for a step`, whole: true },
  { name: "step_minutes", label: t`Minutes for a step`, whole: true },
  { name: "storage_gb", label: t`Storage, in GB`, whole: false },
  { name: "compute_hours", label: t`Compute hours in a month`, whole: false },
  { name: "model_tokens", label: t`Tokens of provided models in a month`, whole: true },
];

const number =
  (whole: boolean): Check =>
  ({ value }) =>
    (whole ? /^\d*$/ : /^\d*\.?\d*$/).test(value) ? undefined : t`Enter a number, or nothing`;

/** What the operator allows. An empty field goes back to the limit of the installation. */
export function LimitsSheet({ data, onClose }: { data: OrganizationGetOutput; onClose: () => void }) {
  const client = useQueryClient();
  const path = { organization: data.slug };
  const save = useMutation({
    ...organizationLimitsSetMutation(),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: organizationGetOptions({ path }).queryKey });
      onClose();
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: {
      ...(Object.fromEntries(FIELDS.map(({ name }) => [name, data.limits[name]?.toString() ?? ""])) as Record<
        Name,
        string
      >),
      pools: data.pools.join(", "),
    },
    onSubmit: ({ value: { pools, ...limits } }) =>
      save.mutate({
        path,
        body: {
          ...(Object.fromEntries(
            Object.entries(limits).map(([name, text]) => [name, text === "" ? null : Number(text)]),
          ) as Record<Name, number | null>),
          pools: pools.split(/[\s,]+/).filter(Boolean),
        },
      }),
  });
  return (
    <Sheet open onOpenChange={(next) => !next && onClose()}>
      <SheetContent className="sm:max-w-120">
        <Form form={form} className="flex h-full min-h-0 flex-col">
          <SheetHeader>
            <SheetTitle>
              <Trans>Limits of {data.name}</Trans>
            </SheetTitle>
            <SheetDescription>
              <Trans>An empty field goes back to the limit of the installation.</Trans>
            </SheetDescription>
          </SheetHeader>
          <FieldGroup className="min-h-0 flex-1 gap-5 overflow-auto p-5">
            {FIELDS.map(({ name, label, whole }) => (
              <form.AppField key={name} name={name} validators={{ onSubmit: number(whole) }}>
                {(field) => <field.TextField id={name} label={label} inputMode="decimal" placeholder={t`No limit`} />}
              </form.AppField>
            ))}
            <form.AppField name="pools">
              {(field) => (
                <field.TextField
                  id="pools"
                  label={t`Pools besides default`}
                  description={t`Names with commas between them. Empty for every pool.`}
                  className="font-mono"
                />
              )}
            </form.AppField>
          </FieldGroup>
          <SheetFooter className="flex-row justify-end">
            <Button type="button" variant="outline" onClick={onClose}>
              <Trans>Cancel</Trans>
            </Button>
            <Button type="submit" disabled={save.isPending}>
              <Trans>Save</Trans>
            </Button>
          </SheetFooter>
        </Form>
      </SheetContent>
    </Sheet>
  );
}
