import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { Form, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@datenstrecke/ui/components/field";
import { RadioGroup, RadioGroupItem } from "@datenstrecke/ui/components/radio-group";

import { type Dropped, dropUsual, type DropWay, dropWays } from "../model/file-drops";

type Props = { dropped: Dropped | undefined; onClose: () => void; onDecide: (way: DropWay) => void };

/** Asks what becomes of a file that was dropped where another one is already. */
export const FileDropDialog = ({ dropped, ...props }: Props) => (
  <Dialog open={dropped !== undefined} onOpenChange={(open) => !open && props.onClose()}>
    <DialogContent>{dropped && <DropForm dropped={dropped} {...props} />}</DialogContent>
  </Dialog>
);

function DropForm({ dropped, onClose, onDecide }: Props & { dropped: Dropped }) {
  const { file, before, dataset } = dropped;
  const form = useAppForm({
    defaultValues: { way: dropUsual(dropped) },
    onSubmit: ({ value }) => {
      onDecide(value.way);
      onClose();
    },
  });
  const texts: Record<DropWay, { title: string; hint: string }> = {
    replace: {
      title: t`Replace ${before}`,
      hint: t`Every branch reads the new rows, and prod with its next build. The old file is gone.`,
    },
    switch: {
      title: t`Read the new file on this branch`,
      hint: t`The old file stays, and prod goes on with it until you publish.`,
    },
    add: {
      title: t`Add a dataset of its own`,
      hint: dataset ? t`${dataset} stays as it is.` : t`The file gets another name.`,
    },
  };
  return (
    <Form form={form} className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>
          <Trans>What is {file.name} for?</Trans>
        </DialogTitle>
        <DialogDescription>
          {dataset ? (
            <Trans>
              <Name>{dataset}</Name> reads the uploaded file <Name>{before}</Name>.
            </Trans>
          ) : (
            <Trans>A file with this name is uploaded already. Nothing on this branch reads it.</Trans>
          )}
        </DialogDescription>
      </DialogHeader>
      <form.Field name="way">
        {(field) => (
          <FieldSet>
            <FieldLegend variant="label" className="sr-only">
              <Trans>What to do with the file</Trans>
            </FieldLegend>
            <RadioGroup value={field.state.value} onValueChange={(value) => field.handleChange(value as DropWay)}>
              {dropWays(dropped).map((way) => (
                <Field key={way} orientation="horizontal">
                  <RadioGroupItem id={`drop-${way}`} value={way} />
                  <FieldContent>
                    <FieldLabel htmlFor={`drop-${way}`}>{texts[way].title}</FieldLabel>
                    <FieldDescription>{texts[way].hint}</FieldDescription>
                  </FieldContent>
                </Field>
              ))}
            </RadioGroup>
          </FieldSet>
        )}
      </form.Field>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit">
          <Trans>Use the file</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}
