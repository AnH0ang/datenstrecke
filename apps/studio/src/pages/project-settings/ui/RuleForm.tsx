import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { useEnvironment } from "@/entities/environment";
import { Form, useAppForm } from "@/shared/form";
import { StatusBadge } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { FieldGroup, FieldLegend, FieldSet } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";

import { EVENTS, flip, type Rule } from "../model/rules";

type Props = {
  rule: Rule;
  /** Whether the rule is new. */
  fresh: boolean;
  /** The channels of the project. */
  channels: string[];
  saving: boolean;
  onSave: (rule: Rule) => void;
  onClose: () => void;
};

/** Which events go to which channels. */
export function RuleForm({ rule, fresh, channels, saving, onSave, onClose }: Props) {
  const { branch } = useEnvironment();
  const form = useAppForm({ defaultValues: rule, onSubmit: ({ value }) => onSave(value) });
  const names = [...new Set([...channels, ...rule.to])];
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{fresh ? t`New rule` : t`Edit the rule`}</SheetTitle>
        <SheetDescription>
          <Trans>One commit on {branch}. prod follows it after you publish.</Trans>
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.Field name="when">
          {(field) => (
            <FieldSet className="gap-3">
              <FieldLegend variant="label" className="font-bold">
                <Trans>When this happens in prod</Trans>
              </FieldLegend>
              {EVENTS.map(({ key, title, hint }) => (
                <Label key={key} className="items-start font-normal">
                  <Checkbox
                    checked={field.state.value.includes(key)}
                    onCheckedChange={(on) => field.handleChange((chosen) => flip(chosen, key, on === true))}
                  />
                  <span>
                    <span className="block leading-4">{title}</span>
                    <span className="text-xs text-muted-foreground">{hint}</span>
                  </span>
                </Label>
              ))}
            </FieldSet>
          )}
        </form.Field>
        <form.Field name="to">
          {(field) => (
            <FieldSet className="gap-3">
              <FieldLegend variant="label" className="font-bold">
                <Trans>Send a message to</Trans>
              </FieldLegend>
              {names.map((name) => (
                <Label key={name} className="font-normal">
                  <Checkbox
                    checked={field.state.value.includes(name)}
                    onCheckedChange={(on) => field.handleChange((chosen) => flip(chosen, name, on === true))}
                  />
                  <span className="font-mono text-[0.8125rem]">{name}</span>
                  {!channels.includes(name) && (
                    <StatusBadge tone="warning">
                      <Trans>No such channel yet</Trans>
                    </StatusBadge>
                  )}
                </Label>
              ))}
              {!names.length && (
                <p className="text-sm text-muted-foreground">
                  <Trans>Add a channel first.</Trans>
                </p>
              )}
            </FieldSet>
          )}
        </form.Field>
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <form.Subscribe selector={({ values: { when, to } }) => when.length > 0 && to.length > 0}>
          {(ready) => (
            <Button type="submit" disabled={!ready || saving}>
              <Trans>Save to the branch</Trans>
            </Button>
          )}
        </form.Subscribe>
      </SheetFooter>
    </Form>
  );
}
