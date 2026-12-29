import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CopyIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  triggerListOptions,
  type TriggerListOutputTriggers,
  triggerWebhookCreateMutation,
  triggerWebhookDeleteMutation,
} from "@/shared/api";
import { ActionButton, Ago, Confirm, Name } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

type Props = { trigger: TriggerListOutputTriggers | undefined; blocked: string | undefined; onClose: () => void };

/** Makes the address that starts a trigger, shows it once, and takes it back. */
export const WebhookDialog = ({ trigger, ...props }: Props) => (
  <Dialog open={trigger !== undefined} onOpenChange={(open) => !open && props.onClose()}>
    <DialogContent className="sm:max-w-140">{trigger && <Address trigger={trigger} {...props} />}</DialogContent>
  </Dialog>
);

function Address({ trigger, blocked, onClose }: Props & { trigger: TriggerListOutputTriggers }) {
  const { path } = useEnvironment();
  const client = useQueryClient();
  const [leaving, setLeaving] = useState(false);
  const options = {
    onSuccess: () => void client.invalidateQueries({ queryKey: triggerListOptions({ path }).queryKey }),
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const make = useMutation({ ...triggerWebhookCreateMutation(), ...options });
  const remove = useMutation({
    ...triggerWebhookDeleteMutation(),
    ...options,
    onSuccess: () => {
      options.onSuccess();
      toast.success(t`The address no longer works`);
      onClose();
    },
  });
  const target = { path: { ...path, name: trigger.name } };
  const known = trigger.webhook_address;
  const pending = make.isPending || remove.isPending;
  return (
    <>
      <DialogHeader>
        <DialogTitle>
          <Trans>
            Address of <Name>{trigger.name}</Name>
          </Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            A POST request to it starts this trigger, without a token. Whoever has the address can also choose the
            parameters of the project for that run, and nothing else.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      {make.data ? (
        <div className="space-y-4">
          <Alert>
            <AlertTitle>
              <Trans>Copy it now</Trans>
            </AlertTitle>
            <AlertDescription>
              <Trans>It cannot be shown again. If you lose it, make a new one.</Trans>
            </AlertDescription>
          </Alert>
          <Copied id="webhook-address" label={t`Address`} text={make.data.url} />
          <Copied id="webhook-example" label={t`Example`} text={exampleOf(make.data.url, trigger.params)} />
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          {known ? (
            <>
              <Trans>
                {known.created_by} made one <Ago at={known.created_at} />.
              </Trans>{" "}
              {known.used_at ? (
                <Trans>
                  The last call came <Ago at={known.used_at} />.
                </Trans>
              ) : (
                t`Nobody has called it yet.`
              )}{" "}
              <Trans>A new address takes its place at once.</Trans>
            </>
          ) : (
            t`It has no address yet.`
          )}
        </p>
      )}
      <DialogFooter>
        {make.data ? (
          <Button onClick={onClose}>
            <Trans>Done</Trans>
          </Button>
        ) : (
          <>
            {known && (
              <ActionButton variant="destructive" blocked={blocked} disabled={pending} onClick={() => setLeaving(true)}>
                <Trans>Take it back</Trans>
              </ActionButton>
            )}
            <ActionButton blocked={blocked} disabled={pending} onClick={() => make.mutate(target)}>
              {known ? t`Make a new address` : t`Make an address`}
            </ActionButton>
          </>
        )}
      </DialogFooter>
      <Confirm
        open={leaving}
        onOpenChange={setLeaving}
        title={t`Take back the address of ${trigger.name}?`}
        description={t`It stops working at once, and whoever calls it gets an error. The same address cannot come back, only a new one.`}
        action={t`Take it back`}
        destructive
        onConfirm={() => remove.mutate(target)}
      />
    </>
  );
}

/** For a shell, where a quote inside the quotes needs an escape. */
const exampleOf = (url: string, params: Record<string, string>) =>
  `curl --request POST --header "Content-Type: application/json" --data '${JSON.stringify({ params }).replaceAll("'", "'\\''")}' "${url}"`;

const Copied = ({ id, label, text }: { id: string; label: string; text: string }) => (
  <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <div className="flex gap-2">
      <Input id={id} readOnly value={text} className="font-mono text-xs" onFocus={(event) => event.target.select()} />
      <Button
        type="button"
        variant="outline"
        aria-label={t`Copy: ${label}`}
        onClick={() => {
          void navigator.clipboard.writeText(text);
          toast.success(t`Copied`);
        }}
      >
        <CopyIcon /> <Trans>Copy</Trans>
      </Button>
    </div>
  </Field>
);
