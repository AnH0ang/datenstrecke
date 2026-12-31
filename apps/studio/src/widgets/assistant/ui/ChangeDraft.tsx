import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { SparklesIcon, Undo2Icon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { changeDraftCreate, errorText } from "@/shared/api";
import { ActionButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { changeFacts, type Columns, lastTry } from "../model/change-draft";
import { useTries } from "../model/tries";
import { useLanguageModel } from "../model/use-language-model";
import { Told } from "./Detail";
import { Tokens } from "./Tokens";

export type ChangeText = { title: string; about: string };

/** Lets the model write the text of a publish. It lands in the fields, and is saved only by the person. */
export function ChangeDraft({
  head,
  columns,
  because,
  text,
  onText,
}: {
  /** The last commit of the branch. */
  head: string;
  /** Undefined as long as they are being compared. */
  columns: Columns | undefined;
  because: string[];
  /** What stands in the fields now. */
  text: () => ChangeText;
  onText: (next: ChangeText) => void;
}) {
  const { path, project, env, branch, allowed, locked } = useEnvironment();
  const { model } = useLanguageModel(!allowed("assistant:use") && !allowed("connection:read"));
  const tries = useTries((state) => state.tries);
  const drafting = useMutation({
    mutationFn: async (language_model: string) => {
      const before = text();
      const desk = { project, branch, seesRows: (model?.sees_rows ?? false) && !allowed("dataset:preview") };
      const tried = lastTry(tries, project, env);
      const about = await changeFacts(desk, { head, columns: columns ?? { problem: "" }, because, tried });
      const { data } = await changeDraftCreate({ path, body: { language_model, branch, about }, throwOnError: true });
      return { ...data, before };
    },
    onSuccess: ({ title, description }) => onText({ title, about: description }),
  });
  if (!model) return null;
  const { data, error, isPending } = drafting;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <ActionButton
          size="sm"
          variant="secondary"
          blocked={locked ?? (columns ? undefined : t`The columns are still being compared with prod`)}
          disabled={isPending}
          onClick={() => drafting.mutate(model.name)}
        >
          {isPending ? <Spinner /> : <SparklesIcon />} {data ? t`Draft it again` : t`Draft it`}
        </ActionButton>
        {data && !isPending && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              onText(data.before);
              drafting.reset();
            }}
          >
            <Undo2Icon /> <Trans>Undo</Trans>
          </Button>
        )}
        <p className="min-w-0 flex-1 basis-60 text-xs text-muted-foreground" aria-live="polite">
          {isPending
            ? t`${model.name} is writing`
            : data
              ? t`Written by the model, and not saved yet. Correct it, and add why you made the change.`
              : t`The assistant writes both from the changes, the columns and the last try. You edit it.`}
        </p>
      </div>
      {error && !isPending && <p className="text-sm wrap-break-word text-destructive-ink">{errorText(error)}</p>}
      {data && !isPending && (
        <>
          <Tokens usage={data.usage} />
          <Told about={t`the change`}>{data.sent}</Told>
        </>
      )}
    </div>
  );
}
